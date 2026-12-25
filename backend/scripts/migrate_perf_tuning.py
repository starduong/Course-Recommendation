"""Tối ưu hiệu suất DB (25/12/2026) – chỉ THÊM đối tượng, không sửa / xóa dữ liệu. Chạy lại nhiều lần không sao.

1. Bảng data_versions + trigger trg_interactions_version: mỗi câu lệnh ghi vào interactions tăng bộ đếm 1 lần.
   Engine gợi ý đọc 1 dòng này thay vì đếm toàn bộ interactions ở MỌI request (hybrid_service.interactions_stamp).
2. ANALYZE các bảng chính để planner có thống kê mới.

    python -m scripts.migrate_perf_tuning
"""
from sqlalchemy import text

from app.db.ddl_extras import statements
from app.db.models import DataVersion
from app.db.session import engine


def main() -> None:
    DataVersion.__table__.create(engine, checkfirst=True)
    with engine.begin() as c:
        for st in statements():
            c.execute(text(st))
        v = c.execute(text("SELECT version FROM data_versions WHERE name = 'interactions'")).scalar()
        trg = c.execute(text("SELECT count(*) FROM pg_trigger WHERE tgname = 'trg_interactions_version'")).scalar()
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        for t in ("interactions", "courses", "users", "learner_profiles", "course_chunks"):
            c.execute(text(f"ANALYZE {t}"))
    print(f"data_versions.interactions = {v}; trigger: {trg}; ANALYZE xong")


if __name__ == "__main__":
    main()
