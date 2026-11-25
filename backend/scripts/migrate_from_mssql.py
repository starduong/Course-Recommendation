"""Chuyển TOÀN BỘ dữ liệu hiện có từ SQL Server (CourseRecDB) sang PostgreSQL + pgvector.

Giữ nguyên khóa chính (users.id, courses.id, interactions.id …) để các ID đang dùng – ví dụ
TEST_USER_n_ID / TEST_USER_n_COURSE_ID trong .env, trạng thái not_learned của manual test,
log, lịch sử gợi ý – vẫn đúng sau khi chuyển. Cột VARBINARY (float32 little-endian) được đổi
sang kiểu vector(1024) của pgvector.

    python -m scripts.init_db                                   # tạo DB PostgreSQL + extension + bảng (trống)
    python -m scripts.migrate_from_mssql --source "<URL SQL Server>"
    python -m scripts.migrate_from_mssql --source "<URL>" --force   # xóa dữ liệu PostgreSQL rồi chuyển lại

URL nguồn ví dụ (truyền qua tham số, không lưu vào file):
    "mssql+pyodbc://sa:<mật_khẩu>@localhost/CourseRecDB?driver=ODBC+Driver+17+for+SQL+Server&TrustServerCertificate=yes"
Cần gói pyodbc (chỉ dùng cho script này).
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from sqlalchemy import create_engine, insert, text  # noqa: E402

from app.db import models  # noqa: E402,F401
from app.db.session import Base, engine as pg  # noqa: E402

log = logging.getLogger("migrate_from_mssql")
VECTOR_COLS = {("learner_profiles", "profile_vector"), ("learner_profiles", "career_vector"),
               ("course_embeddings", "vector")}
CHUNK = 5000


def to_vector(b):
    return None if b is None else np.frombuffer(bytes(b), dtype="<f4").astype(np.float32)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="SQLAlchemy URL của SQL Server nguồn")
    ap.add_argument("--force", action="store_true", help="xóa dữ liệu hiện có trong PostgreSQL trước khi chuyển")
    a = ap.parse_args()
    src = create_engine(a.source)
    tables = Base.metadata.sorted_tables  # thứ tự phụ thuộc khóa ngoại
    t0 = time.time()

    with pg.begin() as c:
        n_exist = sum(c.execute(text(f'SELECT COUNT(*) FROM "{t.name}"')).scalar() for t in tables)
        if n_exist and not a.force:
            log.error("PostgreSQL đã có %d dòng. Dùng --force để xóa và chuyển lại.", n_exist)
            sys.exit(1)
        if n_exist:
            c.execute(text("TRUNCATE " + ", ".join(f'"{t.name}"' for t in tables) + " RESTART IDENTITY CASCADE"))
            log.warning("Đã xóa dữ liệu PostgreSQL cũ")

    report = []
    with src.connect() as s, pg.begin() as c:
        for t in tables:
            cols = [col.name for col in t.columns]
            rows = s.execute(text(f"SELECT {', '.join('[' + x + ']' for x in cols)} FROM [{t.name}]")).mappings().all()
            data = []
            for r in rows:
                d = dict(r)
                for col in cols:
                    if (t.name, col) in VECTOR_COLS:
                        d[col] = to_vector(d[col])
                data.append(d)
            for i in range(0, len(data), CHUNK):
                c.execute(insert(t), data[i:i + CHUNK])
            # đồng bộ sequence của khóa chính tự tăng với giá trị lớn nhất đã chuyển
            pk = [col for col in t.primary_key.columns if col.autoincrement is True or
                  (col.autoincrement == "auto" and len(t.primary_key.columns) == 1 and col.type.python_type is int)]
            for col in pk:
                seq = c.execute(text("SELECT pg_get_serial_sequence(:t, :c)"), {"t": t.name, "c": col.name}).scalar()
                if seq:
                    c.execute(text(f"SELECT setval('{seq}', COALESCE((SELECT MAX(\"{col.name}\") FROM \"{t.name}\"), 0) + 1, false)"))
            report.append((t.name, len(rows)))
            log.info("%-22s %8d dòng", t.name, len(rows))

    # kiểm tra số dòng hai phía
    with src.connect() as s, pg.connect() as c:
        bad = [(n, k, c.execute(text(f'SELECT COUNT(*) FROM "{n}"')).scalar()) for n, k in report
               if c.execute(text(f'SELECT COUNT(*) FROM "{n}"')).scalar() != s.execute(text(f"SELECT COUNT(*) FROM [{n}]")).scalar()]
    if bad:
        log.error("Lệch số dòng: %s", bad)
        sys.exit(1)
    log.info("Hoàn tất: %d bảng, %d dòng, %.0fs – số dòng khớp 100%%", len(report), sum(k for _, k in report), time.time() - t0)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
