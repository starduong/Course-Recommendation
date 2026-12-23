"""Lịch sử học (đăng ký / hoàn thành), khóa học đã lưu và nhật ký hoạt động."""
from __future__ import annotations

import math
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFound
from app.db import models as M
from app.schemas import EnrollIn, EnrollUpdateIn
from app.services.common import card, learner_counts, log_event, user_course_state


def _course(db: Session, course_id: int) -> M.Course:
    c = db.get(M.Course, course_id)
    if c is None or not c.is_active:
        raise NotFound("khóa học")
    return c


def my_courses(db: Session, user_id: int, status: str | None = None) -> list[dict]:
    stmt = (select(M.Interaction, M.Course).join(M.Course, M.Course.id == M.Interaction.course_id)
            .where(M.Interaction.user_id == user_id)
            .order_by(M.Interaction.interaction_date.desc(), M.Interaction.id.desc()))
    if status:
        stmt = stmt.where(M.Interaction.status == status)
    saved, st = user_course_state(db, user_id)
    rows = db.execute(stmt).all()
    cnt = learner_counts(db, [c.id for _, c in rows])
    return [{"course": card(c, saved, st, cnt), "status": i.status, "rating": i.rating, "date": i.interaction_date,
             "source": i.source, "updated_at": i.updated_at} for i, c in rows]


def enroll(db: Session, user_id: int, data: EnrollIn) -> dict:
    c = _course(db, data.course_id)
    it = db.scalar(select(M.Interaction).where(M.Interaction.user_id == user_id, M.Interaction.course_id == c.id))
    if it is None:
        it = M.Interaction(user_id=user_id, course_id=c.id, status=data.status, rating=data.rating,
                           interaction_date=data.interaction_date or date.today(), source="web")
        db.add(it)
    else:
        it.status, it.rating = data.status, data.rating or it.rating
        if data.interaction_date:
            it.interaction_date = data.interaction_date
    db.commit()
    log_event(db, user_id, "complete", c.id)
    return {"course_id": c.id, "status": it.status, "rating": it.rating, "date": it.interaction_date}


def update(db: Session, user_id: int, course_id: int, data: EnrollUpdateIn) -> dict:
    it = db.scalar(select(M.Interaction).where(M.Interaction.user_id == user_id, M.Interaction.course_id == course_id))
    if it is None:
        raise NotFound("lượt học")
    if data.status:
        it.status = data.status
    if data.rating is not None:
        it.rating = data.rating
    db.commit()
    ev = {"completed": "complete", "not_learned": "mark_not_learned"}.get(it.status, "update_progress")
    log_event(db, user_id, ev, course_id)
    return {"course_id": course_id, "status": it.status, "rating": it.rating, "date": it.interaction_date}


def remove(db: Session, user_id: int, course_id: int) -> None:
    it = db.scalar(select(M.Interaction).where(M.Interaction.user_id == user_id, M.Interaction.course_id == course_id))
    if it is None:
        raise NotFound("lượt học")
    if it.source == "dataset":
        raise AppError(409, "dataset_history", "Không thể xóa lịch sử học gốc của bộ dữ liệu")
    db.delete(it)
    db.commit()
    log_event(db, user_id, "unenroll", course_id)


def saved(db: Session, user_id: int) -> list[dict]:
    rows = db.execute(select(M.SavedCourse, M.Course).join(M.Course, M.Course.id == M.SavedCourse.course_id)
                      .where(M.SavedCourse.user_id == user_id).order_by(M.SavedCourse.created_at.desc())).all()
    sv, st = user_course_state(db, user_id)
    cnt = learner_counts(db, [c.id for _, c in rows])
    return [{"course": card(c, sv, st, cnt), "saved_at": s.created_at} for s, c in rows]


def save(db: Session, user_id: int, course_id: int) -> None:
    _course(db, course_id)
    if db.get(M.SavedCourse, (user_id, course_id)) is None:
        db.add(M.SavedCourse(user_id=user_id, course_id=course_id))
        db.commit()
        log_event(db, user_id, "save", course_id)


def unsave(db: Session, user_id: int, course_id: int) -> None:
    s = db.get(M.SavedCourse, (user_id, course_id))
    if s is not None:
        db.delete(s)
        db.commit()
        log_event(db, user_id, "unsave", course_id)


EVENT_LABEL = {"view_course": "View Course", "search": "Search", "save": "Save Course", "unsave": "Unsave Course",
               "enroll": "Start Learning", "complete": "Completed", "update_progress": "Update Progress",
               "mark_not_learned": "Marked as Not Learned", "unenroll": "Remove from History",
               "recommend": "Recommendation Generated", "profile_update": "User Profile Updated",
               "login": "Login", "logout": "Logout", "register": "Register"}


def activity(db: Session, user_id: int, page: int, page_size: int, event: str | None = None) -> dict:
    cond = [M.ActivityLog.user_id == user_id]
    if event:
        cond.append(M.ActivityLog.event_type == event)
    total = db.scalar(select(func.count()).select_from(M.ActivityLog).where(*cond)) or 0
    rows = db.execute(select(M.ActivityLog, M.Course.title).outerjoin(M.Course, M.Course.id == M.ActivityLog.course_id)
                      .where(*cond).order_by(M.ActivityLog.created_at.desc(), M.ActivityLog.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    items = [{"id": a.id, "event_type": a.event_type, "label": EVENT_LABEL.get(a.event_type, a.event_type),
              "course_id": a.course_id, "course_title": t, "detail": a.detail, "created_at": a.created_at} for a, t in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": max(1, math.ceil(total / page_size))}
