from __future__ import annotations

import logging

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from app.db import models as M
from recsys.text import split_list

log = logging.getLogger(__name__)


def log_event(db: Session, user_id: int | None, event: str, course_id: int | None = None, detail: str | None = None,
              commit: bool = True) -> None:
    db.add(M.ActivityLog(user_id=user_id, event_type=event, course_id=course_id, detail=(detail or None) and detail[:1000]))
    if commit:
        db.commit()


def user_course_state(db: Session, user_id: int | None) -> tuple[set[int], dict[int, str]]:
    if not user_id:
        return set(), {}
    saved = set(db.scalars(select(M.SavedCourse.course_id).where(M.SavedCourse.user_id == user_id)))
    # chỉ lượt "đã học"; khóa not_learned được xem như chưa học ở mọi nơi (thẻ khóa, bộ lọc, gợi ý)
    status = dict(db.execute(select(M.Interaction.course_id, M.Interaction.status)
                             .where(M.Interaction.user_id == user_id,
                                    M.Interaction.status.in_(M.LEARNED_STATUSES))).all())
    return saved, status


def card(c: M.Course, saved: set[int] | None = None, status: dict[int, str] | None = None) -> dict:
    return {
        "id": c.id, "course_key": c.course_key, "slug": c.slug, "title": c.title,
        "description": c.description, "level": c.level, "domain": c.domain, "subdomain": c.subdomain,
        "specialization": c.specialization, "series": c.series, "series_order": c.series_order, "partner": c.partner,
        "duration_hours": c.duration_hours, "rating": c.rating, "rating_count": c.rating_count,
        "enrollment_count": c.enrollment_count, "learners_in_data": c.learners_in_data,
        "skills": split_list(c.skills_text)[:12], "is_saved": bool(saved and c.id in saved),
        "status": (status or {}).get(c.id), "is_active": c.is_active,
    }


# cột văn bản dài không dùng cho thẻ khóa học – không nạp khi dựng danh sách (catalog 4.014 khóa)
_HEAVY = (M.Course.content, M.Course.embedding_text, M.Course.learning_objectives, M.Course.recommended_background,
          M.Course.prerequisite_raw, M.Course.required_skills_text)


def courses_by_index(db: Session, idxs: Iterable[int] | None = None) -> dict[int, M.Course]:
    """{vector_index: Course} – chỉ các khóa `idxs` (None = toàn bộ), không nạp cột văn bản dài."""
    stmt = select(M.Course).options(*(defer(c) for c in _HEAVY))
    if idxs is not None:
        idxs = sorted({int(i) for i in idxs})
        if not idxs:
            return {}
        stmt = stmt.where(M.Course.vector_index.in_(idxs))
    return {c.vector_index: c for c in db.scalars(stmt)}


def hidden_indexes(db: Session) -> set[int]:
    """vector_index của các khóa đang ẩn (is_active = false) – bộ lọc của engine gợi ý."""
    return set(db.scalars(select(M.Course.vector_index).where(M.Course.is_active.is_(False))))
