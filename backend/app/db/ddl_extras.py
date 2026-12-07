"""Đối tượng DB không khai báo được bằng SQLAlchemy model: trigger kiểm tra số chiều vector (ràng buộc liên bảng).

Dùng chung cho scripts/init_db.py (cài mới + xuất schema.sql) và scripts/migrate_hybrid.py. Idempotent.
Chỉ mục HNSW theo từng mô hình (ix_cce_hnsw_m<id>) tạo khi xuất bản mô hình (scripts/migrate_hybrid.ensure_ann_index),
vì cần id + số chiều của mô hình.
"""
from __future__ import annotations

from sqlalchemy import text

FUNCTIONS = [
    """CREATE OR REPLACE FUNCTION check_embedding_dim() RETURNS trigger AS $$
DECLARE d integer;
BEGIN
    SELECT dim INTO d FROM embedding_models WHERE id = NEW.model_id;
    IF d IS NULL THEN
        RAISE EXCEPTION 'embedding model % không tồn tại', NEW.model_id;
    END IF;
    IF vector_dims(NEW.vector) <> d THEN
        RAISE EXCEPTION 'vector % chiều, mô hình % yêu cầu % chiều', vector_dims(NEW.vector), NEW.model_id, d;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql""",
    """CREATE OR REPLACE FUNCTION check_lexical_dim() RETURNS trigger AS $$
DECLARE v integer;
BEGIN
    SELECT vocab_size INTO v FROM rec_model_versions WHERE id = NEW.model_version_id;
    IF (NEW.weights::text ~ ('/' || v || '$')) IS NOT TRUE THEN
        RAISE EXCEPTION 'sparsevec không khớp vocab_size % của phiên bản %', v, NEW.model_version_id;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql""",
]
TRIGGERS = [  # (bảng, tên trigger, hàm)
    ("course_chunk_embeddings", "trg_cce_dim", "check_embedding_dim"),
    ("learner_profile_chunk_embeddings", "trg_lpce_dim", "check_embedding_dim"),
    ("course_chunk_lexical", "trg_ccl_dim", "check_lexical_dim"),
]


def statements() -> list[str]:
    out = list(FUNCTIONS)
    for tbl, trg, fn in TRIGGERS:
        out.append(f"DROP TRIGGER IF EXISTS {trg} ON {tbl}")
        out.append(f"CREATE TRIGGER {trg} BEFORE INSERT OR UPDATE ON {tbl} FOR EACH ROW EXECUTE FUNCTION {fn}()")
    return out


def install(conn) -> None:
    for st in statements():
        conn.execute(text(st))
