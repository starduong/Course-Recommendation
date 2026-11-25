from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as M
from recsys.engine import split_list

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


def courses_by_index(db: Session) -> dict[int, M.Course]:
    return {c.vector_index: c for c in db.scalars(select(M.Course))}
