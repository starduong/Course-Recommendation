"""Migration: lược đồ lưu trữ vector cho mô hình Lai CombSUM · CF + từ vựng + ngữ nghĩa (docs/VECTOR_DB.md).

    python -m scripts.migrate_hybrid status
    python -m scripts.migrate_hybrid apply      # tạo bảng + trigger kiểm tra số chiều + chỉ mục (không đụng bảng cũ)
    python -m scripts.migrate_hybrid rollback   # gỡ các bảng mới (bảng course_embeddings bge-m3 cũ giữ nguyên)

Sau `apply`, chạy `python -m scripts.build_hybrid` để huấn luyện và nạp dữ liệu vào các bảng.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import inspect, text  # noqa: E402

from app.db import models as M  # noqa: E402
from app.db.ddl_extras import install as install_ddl_extras  # noqa: E402
from app.db.session import Base, engine  # noqa: E402

log = logging.getLogger("migrate_hybrid")
TABLES = [M.EmbeddingModel.__table__, M.RecModelVersion.__table__, M.CourseChunk.__table__,
          M.CourseChunkEmbedding.__table__, M.LexicalTerm.__table__, M.CourseChunkLexical.__table__,
          M.LearnerProfileChunk.__table__, M.LearnerProfileChunkEmbedding.__table__, M.FusionWeight.__table__]

def state() -> dict:
    insp = inspect(engine)
    names = set(insp.get_table_names())
    out = {"tables": {t.name: t.name in names for t in TABLES}}
    with engine.connect() as c:
        out["row_counts"] = {t.name: c.execute(text(f"SELECT count(*) FROM {t.name}")).scalar() for t in TABLES if t.name in names}
        if "rec_model_versions" in names:
            out["active_version"] = c.execute(text("SELECT version FROM rec_model_versions WHERE is_active")).scalar()
        out["indexes"] = [r[0] for r in c.execute(text(
            "SELECT indexname FROM pg_indexes WHERE tablename IN ('course_chunk_embeddings','course_chunks',"
            "'learner_profile_chunk_embeddings','course_chunk_lexical','fusion_weights') ORDER BY 1"))]
    return out


def ensure_ann_index(conn, model_id: int, dim: int) -> str:
    """Chỉ mục HNSW cosine cho vector của MỘT mô hình (biểu thức ép kiểu → dùng được với cột không cố định chiều)."""
    name = f"ix_cce_hnsw_m{model_id}"
    conn.execute(text(f"CREATE INDEX IF NOT EXISTS {name} ON course_chunk_embeddings USING hnsw "
                      f"((vector::vector({dim})) vector_cosine_ops) WHERE model_id = {model_id}"))
    return name


def apply() -> None:
    Base.metadata.create_all(engine, tables=TABLES)
    with engine.begin() as c:
        install_ddl_extras(c)               # trigger kiểm tra số chiều (app/db/ddl_extras.py)
        c.execute(text("ALTER TABLE recommendation_runs ALTER COLUMN artifact_version TYPE VARCHAR(60)"))
    from scripts.init_db import export_ddl
    export_ddl(ROOT.parent / "database" / "schema.sql")
    log.info("Đã tạo: %s", ", ".join(t.name for t in TABLES))


def rollback() -> None:
    with engine.begin() as c:
        for t in reversed(TABLES):
            c.execute(text(f"DROP TABLE IF EXISTS {t.name} CASCADE"))
        c.execute(text("DROP FUNCTION IF EXISTS check_embedding_dim() CASCADE"))  # noqa: E501
        c.execute(text("DROP FUNCTION IF EXISTS check_lexical_dim() CASCADE"))
    log.info("Đã gỡ lược đồ vector của mô hình lai")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["status", "apply", "rollback"])
    a = ap.parse_args()
    if a.action == "apply":
        apply()
    elif a.action == "rollback":
        rollback()
    print(json.dumps(state(), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
