from __future__ import annotations

import math

from sqlalchemy import false, func, or_, select, true
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFound
from app.db import models as M
from app.schemas import AdminCourseUpdate, AdminUserUpdate
from app.services.common import card


def _count(db: Session, model, *cond) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*cond)) or 0


def users(db: Session, q: str | None, kind: str | None, page: int, page_size: int) -> dict:
    cond = []
    if q:
        cond.append(or_(M.User.email.ilike(f"%{q}%"), M.User.full_name.ilike(f"%{q}%")))
    if kind == "web":
        cond.append(M.User.is_dataset_user == false())
    elif kind == "dataset":
        cond.append(M.User.is_dataset_user == true())
    total = _count(db, M.User, *cond)
    n_int = (select(M.Interaction.user_id, func.count().label("n")).group_by(M.Interaction.user_id).subquery())
    rows = db.execute(select(M.User, func.coalesce(n_int.c.n, 0)).outerjoin(n_int, n_int.c.user_id == M.User.id)
                      .where(*cond).order_by(M.User.is_dataset_user, M.User.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    items = [{"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role, "is_active": u.is_active,
              "is_dataset_user": u.is_dataset_user, "dataset_user_id": u.dataset_user_id, "created_at": u.created_at,
              "last_login_at": u.last_login_at, "n_interactions": int(n)} for u, n in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": max(1, math.ceil(total / page_size))}


def update_user(db: Session, admin: M.User, user_id: int, data: AdminUserUpdate) -> dict:
    u = db.get(M.User, user_id)
    if u is None:
        raise NotFound("người dùng")
    if u.id == admin.id and (data.role == "user" or data.is_active is False):
        raise AppError(400, "self_demote", "Không thể tự hạ quyền hoặc khóa tài khoản của chính mình")
    if data.role is not None:
        u.role = data.role
    if data.is_active is not None:
        u.is_active = data.is_active
    db.commit()
    return {"id": u.id, "role": u.role, "is_active": u.is_active}


def courses(db: Session, q: str | None, page: int, page_size: int) -> dict:
    cond = [M.Course.title.ilike(f"%{q}%")] if q else []
    total = _count(db, M.Course, *cond)
    n_rec = select(M.RecommendationItem.course_id, func.count().label("n")).group_by(M.RecommendationItem.course_id).subquery()
    n_int = select(M.Interaction.course_id, func.count().label("n")).group_by(M.Interaction.course_id).subquery()
    rows = db.execute(select(M.Course, func.coalesce(n_rec.c.n, 0), func.coalesce(n_int.c.n, 0))
                      .outerjoin(n_rec, n_rec.c.course_id == M.Course.id).outerjoin(n_int, n_int.c.course_id == M.Course.id)
                      .where(*cond).order_by(M.Course.vector_index).offset((page - 1) * page_size).limit(page_size)).all()
    items = [{**card(c), "vector_index": c.vector_index, "n_recommended": int(r), "n_interactions": int(i)} for c, r, i in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": max(1, math.ceil(total / page_size))}


def update_course(db: Session, course_id: int, data: AdminCourseUpdate) -> dict:
    c = db.get(M.Course, course_id)
    if c is None:
        raise NotFound("khóa học")
    c.is_active = data.is_active
    db.commit()
    return {"id": c.id, "is_active": c.is_active}


def activity(db: Session, kind: str, page: int, page_size: int) -> dict:
    # kind: chỉ còn "recommendations" (nhật ký tìm kiếm đã gỡ cùng chức năng Semantic Search)
    total = _count(db, M.RecommendationRun)
    rows = db.execute(select(M.RecommendationRun, M.User.email).join(M.User, M.User.id == M.RecommendationRun.user_id)
                      .order_by(M.RecommendationRun.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    items = [{"id": r.id, "user": e, "preset": r.preset, "n_history": r.n_history, "n_candidates": r.n_candidates,
              "has_profile_vector": r.has_profile_vector, "ncf_available": r.ncf_available,
              "latency_ms": r.latency_ms, "rank_ms": (r.timings or {}).get("rank_ms"), "created_at": r.created_at}
             for r, e in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": max(1, math.ceil(total / page_size))}
