"""Thêm cột recommendation_runs.timings (JSONB, cho phép NULL) – thời gian từng bước của một lần gợi ý (25/12/2026).

Chỉ THÊM cột, không xóa / sửa dữ liệu; các lượt cũ giữ timings = NULL. Chạy lại nhiều lần không sao (IF NOT EXISTS).

    python -m scripts.migrate_run_timings
"""
from sqlalchemy import text

from app.db.session import engine


def main() -> None:
    with engine.begin() as c:
        c.execute(text("ALTER TABLE recommendation_runs ADD COLUMN IF NOT EXISTS timings JSONB"))
        n = c.execute(text("SELECT count(*) FROM recommendation_runs")).scalar()
    print(f"recommendation_runs.timings sẵn sàng ({n} lượt cũ giữ NULL)")


if __name__ == "__main__":
    main()
