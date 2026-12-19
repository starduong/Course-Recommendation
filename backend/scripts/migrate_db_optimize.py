"""Tối ưu lược đồ PostgreSQL (17/12/2026): bỏ bảng / cột / chỉ mục không dùng, thêm ràng buộc, thu hồi dung lượng.

    python -m scripts.migrate_db_optimize status            # xem hiện trạng + những gì sẽ đổi (không ghi)
    python -m scripts.migrate_db_optimize apply             # sao lưu pg_dump → đổi lược đồ (1 giao dịch) → VACUUM FULL
    python -m scripts.migrate_db_optimize prune [--keep N]  # sau mỗi lần xuất bản mô hình: xóa phiên bản không hoạt
                                                            # động (giữ N bản mới nhất để quay lại), rồi VACUUM

Thay đổi của `apply` (idempotent – chạy lại không lỗi):
1. Xóa các phiên bản mô hình không hoạt động trong rec_model_versions; CASCADE xóa từ điển BM25 (lexical_terms),
   vector BM25 của chunk (course_chunk_lexical) và độ quan trọng 54 ô (fusion_weights) của các phiên bản đó.
2. Bỏ bảng: profile_skills (rỗng, ngừng dùng từ 16/11), model_registry (sổ artifact của engine cũ),
   course_embeddings (vector toàn văn cho "Similar courses" – giao diện không hiển thị).
3. Bỏ cột: learner_profiles.{education_level, current_knowledge, learning_goals, learning_history_note,
   profile_text, profile_vector, career_vector, vector_model, vector_dim, vector_updated_at};
   courses.{embedding_text, selection_group}.
4. Bỏ chỉ mục HNSW ix_cce_hnsw_m* (engine tính chính xác bằng NumPy, chỉ mục chưa từng được dùng).
5. Ràng buộc CHECK cho cột liệt kê (interactions.status / source / dataset_split / rating, users.role,
   course_skills.kind, course_categories.kind, taxonomy_aliases.kind); chunk hồ sơ chỉ còn field / career / interests.
6. recommendation_runs.weights, recommendation_items.components: VARCHAR chứa JSON → JSONB.
7. VACUUM FULL ANALYZE, xuất lại database/schema.sql.

Hoàn tác: pg_restore bản sao lưu (đường dẫn in ra khi apply) và khôi phục mã nguồn tương ứng.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.session import engine  # noqa: E402

log = logging.getLogger("migrate_db_optimize")
PG_BIN = Path(r"C:\Program Files\PostgreSQL\17\bin")

DROP_TABLES = ("profile_skills", "model_registry", "course_embeddings")
DROP_COLUMNS = {
    "learner_profiles": ("education_level", "current_knowledge", "learning_goals", "learning_history_note",
                         "profile_text", "profile_vector", "career_vector", "vector_model", "vector_dim",
                         "vector_updated_at"),
    "courses": ("embedding_text", "selection_group"),
}
CHECKS = {  # tên → (bảng, biểu thức); trùng với models.py
    "ck_interaction_status": ("interactions", "status IN ('in_progress', 'completed', 'not_learned')"),
    "ck_interaction_source": ("interactions", "source IN ('dataset', 'web')"),
    "ck_interaction_split": ("interactions", "dataset_split IS NULL OR dataset_split IN ('train', 'val', 'test', 'cf')"),
    "ck_interaction_rating": ("interactions", "rating IS NULL OR rating BETWEEN 0 AND 5"),
    "ck_user_role": ("users", "role IN ('user', 'admin')"),
    "ck_course_skill_kind": ("course_skills", "kind IN ('gained', 'required')"),
    "ck_course_category_kind": ("course_categories", "kind IN ('domain', 'subdomain')"),
    "ck_taxonomy_alias_kind": ("taxonomy_aliases", "kind IN ('field', 'career')"),
    "ck_profile_chunk_key": ("learner_profile_chunks", "chunk_key IN ('field', 'career', 'interests')"),
}
JSONB_COLUMNS = (("recommendation_runs", "weights"), ("recommendation_items", "components"))


def _q(c, sql: str, **kw):
    return c.execute(text(sql), kw)


def status() -> dict:
    with engine.connect() as c:
        tables = {r[0] for r in _q(c, "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
        cols = {(r[0], r[1]) for r in _q(c, "SELECT table_name, column_name FROM information_schema.columns "
                                            "WHERE table_schema = 'public'")}
        checks = {r[0] for r in _q(c, "SELECT conname FROM pg_constraint WHERE contype = 'c'")}
        return {
            "db_size": _q(c, "SELECT pg_size_pretty(pg_database_size(current_database()))").scalar(),
            "versions": [dict(r._mapping) for r in _q(c, "SELECT version, is_active FROM rec_model_versions ORDER BY id")],
            "tables_to_drop": [t for t in DROP_TABLES if t in tables],
            "columns_to_drop": {t: [x for x in cs if (t, x) in cols] for t, cs in DROP_COLUMNS.items()},
            "hnsw_indexes": [r[0] for r in _q(c, "SELECT indexname FROM pg_indexes WHERE indexname LIKE 'ix_cce_hnsw_m%'")],
            "checks_missing": [n for n in CHECKS if n not in checks],
            "json_as_text": [f"{t}.{x}" for t, x in JSONB_COLUMNS if _q(
                c, "SELECT data_type FROM information_schema.columns WHERE table_name = :t AND column_name = :x",
                t=t, x=x).scalar() != "jsonb"],
            "violations": {n: _q(c, f"SELECT count(*) FROM {t} WHERE NOT ({e})").scalar()
                           for n, (t, e) in CHECKS.items() if t in tables},
        }


def backup() -> Path:
    s = get_settings()
    d = ROOT / "backups" / f"optimize_{datetime.now():%Y%m%d_%H%M%S}"
    d.mkdir(parents=True)
    f = d / "courserec_before.dump"
    subprocess.run([str(PG_BIN / "pg_dump.exe"), "-h", s.db_host, "-p", str(s.db_port), "-U", s.db_user,
                    "-d", s.db_name, "-Fc", "-f", str(f)], check=True,
                   env={**os.environ, "PGPASSWORD": s.db_password or ""})
    log.info("Sao lưu: %s (%.0f MB)", f, f.stat().st_size / 2**20)
    return f


def _delete_inactive(c, keep: int) -> list[str]:
    rows = _q(c, "SELECT id, version FROM rec_model_versions WHERE NOT is_active ORDER BY created_at DESC, id DESC").all()
    drop = rows[keep:]
    for vid, _ in drop:
        _q(c, "DELETE FROM rec_model_versions WHERE id = :i", i=vid)   # CASCADE: lexical_terms, course_chunk_lexical, fusion_weights
    return [v for _, v in drop]


def _vacuum(full: bool) -> None:
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text("VACUUM (FULL, ANALYZE)" if full else "VACUUM (ANALYZE)"))


def apply() -> None:
    st = status()
    bad = {k: v for k, v in st["violations"].items() if v}
    if bad:
        raise SystemExit(f"Dữ liệu vi phạm ràng buộc sẽ thêm, chưa đổi gì: {bad}")
    log.info("Trước: %s", st["db_size"])
    backup()
    with engine.begin() as c:
        dropped_versions = _delete_inactive(c, keep=0)
        for t in DROP_TABLES:
            _q(c, f"DROP TABLE IF EXISTS {t}")
        for t, cs in DROP_COLUMNS.items():
            _q(c, f"ALTER TABLE {t} " + ", ".join(f"DROP COLUMN IF EXISTS {x}" for x in cs))
        for ix in st["hnsw_indexes"]:
            _q(c, f"DROP INDEX IF EXISTS {ix}")
        for name, (t, e) in CHECKS.items():
            _q(c, f"ALTER TABLE {t} DROP CONSTRAINT IF EXISTS {name}")
            _q(c, f"ALTER TABLE {t} ADD CONSTRAINT {name} CHECK ({e})")
        for t, x in JSONB_COLUMNS:
            _q(c, f"ALTER TABLE {t} ALTER COLUMN {x} TYPE JSONB USING {x}::jsonb")
    log.info("Đã xóa %d phiên bản không hoạt động: %s", len(dropped_versions), ", ".join(dropped_versions) or "–")
    _vacuum(full=True)
    from scripts.init_db import export_ddl
    export_ddl(ROOT.parent / "database" / "schema.sql")
    log.info("Sau: %s", status()["db_size"])


def prune(keep: int) -> None:
    with engine.begin() as c:
        dropped = _delete_inactive(c, keep)
    log.info("Đã xóa %d phiên bản không hoạt động (giữ %d): %s", len(dropped), keep, ", ".join(dropped) or "–")
    if dropped:
        _vacuum(full=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["status", "apply", "prune"])
    ap.add_argument("--keep", type=int, default=1, help="prune: số phiên bản không hoạt động giữ lại để quay lại")
    a = ap.parse_args()
    if a.action == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=1, default=str))
    elif a.action == "apply":
        apply()
    else:
        prune(a.keep)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
