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


TEST_COURSE_PREFIX = "pytest_course_"


def cleanup_test_courses() -> int:
    """Xóa khóa học do test thêm (tên bắt đầu TEST_COURSE_PREFIX). Chúng luôn là các vector_index cuối (khóa mới nhận
    max + 1) nên xóa xong vector_index vẫn liên tục 0..n-1; nếu không phải (có khóa thật thêm sau) thì dừng, không xóa."""
    from sqlalchemy import func, text
    from app.db.session import SessionLocal, ping
    if not ping()[0]:
        return 0
    with SessionLocal() as db:
        rows = db.execute(select(M.Course.id, M.Course.vector_index)
                          .where(M.Course.title.startswith(TEST_COURSE_PREFIX, autoescape=True))).all()
        if not rows:
            return 0
        n = db.scalar(select(func.count()).select_from(M.Course))
        if sorted(vi for _, vi in rows) != list(range(n - len(rows), n)):
            raise RuntimeError("Khóa học của test không nằm cuối vector_index – không xóa tự động")
        ids = [i for i, _ in rows]
        for t in ("recommendation_items", "activity_logs", "saved_courses", "interactions"):
            db.execute(text(f"DELETE FROM {t} WHERE course_id = ANY(:ids)"), {"ids": ids})
        db.execute(delete(M.Course).where(M.Course.id.in_(ids)))          # chunk (vector, BM25), nhãn: CASCADE
        db.commit()
    from app.services.hybrid_service import hybrid_runtime
    hybrid_runtime.reset()
    return len(ids)


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_users():
    yield
    cleanup_test_courses()
    _cleanup()
