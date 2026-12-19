"""Tạo database PostgreSQL (nếu chưa có), bật extension pgvector, tạo bảng và xuất DDL ra app/database/schema.sql.

    python -m scripts.init_db            # tạo DB + extension vector + bảng còn thiếu
    python -m scripts.init_db --reset    # XÓA toàn bộ bảng của ứng dụng rồi tạo lại (chỉ dữ liệu ứng dụng)
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.dialects import postgresql  # noqa: E402
from sqlalchemy.schema import CreateIndex, CreateTable  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db import models  # noqa: E402,F401 – đăng ký mọi bảng vào Base.metadata
from app.db.session import Base, engine  # noqa: E402

log = logging.getLogger("init_db")


def export_ddl(path: Path) -> None:
    d = postgresql.dialect()
    out = ["-- DDL sinh tự động từ app/db/models.py (python -m scripts.init_db)", "-- PostgreSQL 17 + pgvector", "",
           "CREATE EXTENSION IF NOT EXISTS vector;", ""]
    for t in Base.metadata.sorted_tables:
        out.append(str(CreateTable(t).compile(dialect=d)).strip() + ";\n")
        for ix in sorted(t.indexes, key=lambda i: i.name):
            out.append(str(CreateIndex(ix).compile(dialect=d)).strip() + ";\n")
    from app.db.ddl_extras import statements
    out.append("-- Trigger kiểm tra số chiều vector (app/db/ddl_extras.py)")
    out += [st.strip() + ";\n" for st in statements()]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    log.info("Đã xuất DDL: %s", path)


def ensure_database() -> None:
    s = get_settings()
    admin = create_engine(s.sqlalchemy_url("postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        log.info("Server: %s", c.execute(text("SELECT version()")).scalar())
        if c.execute(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": s.db_name}).scalar() is None:
            c.execute(text(f"CREATE DATABASE \"{s.db_name}\" ENCODING 'UTF8' TEMPLATE template0"))
            log.info("Đã tạo database %s", s.db_name)
    admin.dispose()


def ensure_pgvector() -> None:
    with engine.begin() as c:
        if c.execute(text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")).scalar() is None:
            log.error("PostgreSQL chưa có extension pgvector. Chạy install-pgvector.ps1 (quyền Administrator) rồi thử lại.")
            sys.exit(2)
        c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        log.info("pgvector %s", c.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")).scalar())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    a = ap.parse_args()
    ensure_database()
    ensure_pgvector()
    if a.reset:
        Base.metadata.drop_all(engine)
        log.warning("Đã xóa toàn bộ bảng ứng dụng")
    Base.metadata.create_all(engine)
    from app.db.ddl_extras import install
    with engine.begin() as c:
        install(c)
    log.info("Đã tạo bảng: %s", ", ".join(t.name for t in Base.metadata.sorted_tables))
    export_ddl(ROOT.parent / "database" / "schema.sql")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
