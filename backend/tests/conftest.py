"""Dọn các tài khoản do test tạo ra (email pytest_*@example.com) sau mỗi phiên test."""
from __future__ import annotations

import pytest
from sqlalchemy import delete, select

from app.db import models as M


def _cleanup() -> None:
    from app.db.session import SessionLocal, ping
    if not ping()[0]:
        return
    with SessionLocal() as db:
        ids = list(db.scalars(select(M.User.id).where(M.User.email.startswith("pytest_", autoescape=True),
                                                       M.User.email.endswith("@example.com"))))
        if ids:
            # các bảng tham chiếu users đều ON DELETE CASCADE
            db.execute(delete(M.User).where(M.User.id.in_(ids)))
            db.commit()


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_users():
    yield
    _cleanup()
