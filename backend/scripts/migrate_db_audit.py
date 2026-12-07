"""Migration sau kiểm tra DB (07/12/2026).

    python -m scripts.migrate_db_audit status
    python -m scripts.migrate_db_audit apply      # chỉ mục cho 10 khóa ngoại + xóa vector bge-m3 cũ của hồ sơ (có backup)
    python -m scripts.migrate_db_audit rollback   # bỏ các chỉ mục + nạp lại vector từ backup gần nhất

1. Khóa ngoại thiếu chỉ mục (models.FK_INDEXES): xóa / sửa dòng cha phải quét toàn bảng con.
2. learner_profiles.profile_vector / career_vector / vector_*: vector bge-m3 nguyên khối của hồ sơ – không còn được đọc
   hay ghi (mô hình lai dùng chunk hồ sơ e5-base-v2) → dữ liệu cũ mãi, gây hiểu nhầm. Đặt NULL; cột giữ lại (như các cột
   ngừng dùng khác). Vector tính lại được từ văn bản, nhưng vẫn backup để rollback.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402
from sqlalchemy.schema import CreateIndex  # noqa: E402

from app.db import models as M  # noqa: E402
from app.db.session import engine  # noqa: E402

log = logging.getLogger("migrate_db_audit")
BACKUP_DIR = ROOT / "backups"
VEC_COLS = ("profile_vector", "career_vector", "vector_model", "vector_dim", "vector_updated_at")


def status() -> dict:
    with engine.connect() as c:
        have = {r[0] for r in c.execute(text("SELECT indexname FROM pg_indexes WHERE schemaname = 'public'"))}
        n = c.execute(text("SELECT count(*) FROM learner_profiles WHERE profile_vector IS NOT NULL OR career_vector IS NOT NULL")).scalar()
    return {"fk_indexes": {ix.name: ix.name in have for ix in M.FK_INDEXES}, "profiles_with_old_bge_vectors": n}


def apply() -> None:
    BACKUP_DIR.mkdir(exist_ok=True)
    with engine.begin() as c:
        for ix in M.FK_INDEXES:
            c.execute(text(str(CreateIndex(ix, if_not_exists=True).compile(dialect=engine.dialect))))
        rows = [dict(r._mapping) for r in c.execute(text(
            f"SELECT user_id, {', '.join(VEC_COLS)} FROM learner_profiles "
            "WHERE profile_vector IS NOT NULL OR career_vector IS NOT NULL ORDER BY user_id"))]
        if rows:
            for r in rows:      # vector đọc bằng SQL thô là chuỗi '[...]' của pgvector → lưu nguyên văn
                for k in ("profile_vector", "career_vector"):
                    r[k] = None if r[k] is None else str(r[k])
                r["vector_updated_at"] = r["vector_updated_at"].isoformat() if r["vector_updated_at"] else None
            path = BACKUP_DIR / f"profile_bge_vectors_{datetime.now():%Y%m%d_%H%M%S}.json"
            path.write_text(json.dumps(rows), encoding="utf-8")
            c.execute(text("UPDATE learner_profiles SET profile_vector = NULL, career_vector = NULL, vector_model = NULL, "
                           "vector_dim = NULL, vector_updated_at = NULL WHERE profile_vector IS NOT NULL OR career_vector IS NOT NULL"))
            log.info("Backup + xóa vector bge-m3 cũ của %d hồ sơ → %s", len(rows), path.name)
    from scripts.init_db import export_ddl
    export_ddl(ROOT.parent / "database" / "schema.sql")


def rollback() -> None:
    with engine.begin() as c:
        for ix in M.FK_INDEXES:
            c.execute(text(f"DROP INDEX IF EXISTS {ix.name}"))
        files = sorted(BACKUP_DIR.glob("profile_bge_vectors_*.json"))
        if files:
            rows = json.loads(files[-1].read_text(encoding="utf-8"))
            for r in rows:
                c.execute(text("UPDATE learner_profiles SET profile_vector = CAST(:pv AS vector), career_vector = CAST(:cv AS vector), "
                               "vector_model = :vm, vector_dim = :vd, vector_updated_at = CAST(:vu AS timestamp) WHERE user_id = :u"),
                          {"pv": r["profile_vector"], "cv": r["career_vector"],
                           "vm": r["vector_model"], "vd": r["vector_dim"], "vu": r["vector_updated_at"], "u": r["user_id"]})
            log.info("Nạp lại vector của %d hồ sơ từ %s", len(rows), files[-1].name)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["status", "apply", "rollback"])
    a = ap.parse_args()
    {"apply": apply, "rollback": rollback}.get(a.action, lambda: None)()
    print(json.dumps(status(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
