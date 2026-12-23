from __future__ import annotations

import logging

from collections.abc import Iterable

from sqlalchemy import func, select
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


def learner_counts(db: Session, course_ids: Iterable[int]) -> dict[int, int]:
    """Số người học hiện có của từng khóa: đếm trực tiếp lượt "đã học" trong interactions (gồm cả lượt Completed trên
    web) – cùng nguồn với độ phổ biến của engine. Khác learners_in_data (số của file CSV gốc lúc nạp, không cập nhật)."""
    ids = sorted({int(i) for i in course_ids})
    if not ids:
        return {}
    rows = db.execute(select(M.Interaction.course_id, func.count()).where(
        M.Interaction.course_id.in_(ids), M.Interaction.status.in_(M.LEARNED_STATUSES)).group_by(M.Interaction.course_id))
    return {int(cid): int(n) for cid, n in rows}


def learner_count_subquery():
    """(course_id, n) cho mọi khóa có lượt "đã học" – để sắp xếp "Popular" theo đúng số người học đang hiển thị."""
    return (select(M.Interaction.course_id.label("course_id"), func.count().label("n"))
            .where(M.Interaction.status.in_(M.LEARNED_STATUSES)).group_by(M.Interaction.course_id).subquery())


def card(c: M.Course, saved: set[int] | None = None, status: dict[int, str] | None = None,
         learners: dict[int, int] | None = None) -> dict:
    """Thẻ khóa học. `learners` = learner_counts(...) của các khóa trong danh sách → trường learners_count
    (None khi nơi gọi không cần số người học)."""
    return {
        "id": c.id, "course_key": c.course_key, "slug": c.slug, "title": c.title,
        "description": c.description, "level": c.level, "domain": c.domain, "subdomain": c.subdomain,
        "specialization": c.specialization, "series": c.series, "series_order": c.series_order, "partner": c.partner,
        "duration_hours": c.duration_hours, "rating": c.rating, "rating_count": c.rating_count,
        "enrollment_count": c.enrollment_count, "learners_in_data": c.learners_in_data,
        "skills": split_list(c.skills_text)[:12], "is_saved": bool(saved and c.id in saved),
        "status": (status or {}).get(c.id), "is_active": c.is_active,
        "learners_count": learners.get(c.id, 0) if learners is not None else None,
    }


# cột văn bản dài không dùng cho thẻ khóa học – không nạp khi dựng danh sách (catalog 4.014 khóa)
_HEAVY = (M.Course.content, M.Course.learning_objectives, M.Course.recommended_background,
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
