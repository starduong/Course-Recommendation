"""Đối tượng DB không khai báo được bằng SQLAlchemy model (ràng buộc liên bảng), dùng chung cho scripts/init_db.py
(cài mới + xuất schema.sql) và scripts/migrate_schema_compact.py. Idempotent.

- trg_course_chunk_bm25_dim: vector BM25 của chunk phải đúng số chiều từ điển của phiên bản đang hoạt động
  (course_chunks.bm25 ↔ rec_model_versions.vocab_size). Số chiều vector BGE-M3 không cần trigger: cột kiểu vector(1024).
- trg_interactions_version: tăng bộ đếm phiên bản của bảng interactions (data_versions) – engine gợi ý biết có lượt học
  mới mà không quét bảng.
"""
from __future__ import annotations

from sqlalchemy import text

FUNCTIONS = [
    # sparsevec dạng văn bản '{j:w,…}/N' → N = số chiều. Chưa có phiên bản hoạt động (đang cài mới) thì bỏ qua.
    """CREATE OR REPLACE FUNCTION check_bm25_dim() RETURNS trigger AS $$
DECLARE v integer;
BEGIN
    IF NEW.bm25 IS NULL THEN
        RETURN NEW;
    END IF;
    SELECT vocab_size INTO v FROM rec_model_versions WHERE is_active;
    IF v IS NOT NULL AND (NEW.bm25::text ~ ('/' || v || '$')) IS NOT TRUE THEN
        RAISE EXCEPTION 'course_chunks.bm25 không khớp vocab_size % của phiên bản đang hoạt động', v;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql""",
    # FOR EACH STATEMENT: một câu lệnh ghi (kể cả ghi hàng loạt, TRUNCATE) chỉ tăng phiên bản 1 lần
    """CREATE OR REPLACE FUNCTION bump_data_version() RETURNS trigger AS $$
BEGIN
    UPDATE data_versions SET version = version + 1, updated_at = timezone('UTC', now()) WHERE name = TG_TABLE_NAME;
    RETURN NULL;
END $$ LANGUAGE plpgsql""",
]
TRIGGERS = [  # (bảng, tên trigger, hàm, cột kích hoạt)
    ("course_chunks", "trg_course_chunk_bm25_dim", "check_bm25_dim", "bm25"),
]


VERSIONED_TABLES = ("interactions",)   # bảng có bộ đếm phiên bản trong data_versions


def statements() -> list[str]:
    out = list(FUNCTIONS)
    for tbl, trg, fn, col in TRIGGERS:
        out.append(f"DROP TRIGGER IF EXISTS {trg} ON {tbl}")
        out.append(f"CREATE TRIGGER {trg} BEFORE INSERT OR UPDATE OF {col} ON {tbl} FOR EACH ROW EXECUTE FUNCTION {fn}()")
    for tbl in VERSIONED_TABLES:
        out.append(f"INSERT INTO data_versions (name, version) VALUES ('{tbl}', 0) ON CONFLICT (name) DO NOTHING")
        out.append(f"DROP TRIGGER IF EXISTS trg_{tbl}_version ON {tbl}")
        out.append(f"CREATE TRIGGER trg_{tbl}_version AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON {tbl} "
                   f"FOR EACH STATEMENT EXECUTE FUNCTION bump_data_version()")
    return out


def install(conn) -> None:
    for st in statements():
        conn.execute(text(st))
