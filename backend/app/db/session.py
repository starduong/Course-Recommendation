from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


_settings = get_settings()
# PostgreSQL qua psycopg 3; executemany dùng chế độ "insertmanyvalues" của SQLAlchemy 2 (bulk insert nhanh)
engine = create_engine(_settings.sqlalchemy_url(), pool_pre_ping=True, pool_size=10, max_overflow=10)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ping() -> tuple[bool, str]:
    """(ok, 'PostgreSQL <version> · pgvector <version>')."""
    try:
        with engine.connect() as c:
            v = c.execute(text("SHOW server_version")).scalar()
            pv = c.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")).scalar()
        return True, f"PostgreSQL {v} · pgvector {pv or 'chưa cài'}"
    except Exception as e:  # noqa: BLE001
        return False, str(e).splitlines()[0][:300]
