from __future__ import annotations

import math
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import Date, cast, false, func, or_, select, true
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.db import models as M
from app.db import vector_store
from app.db.session import ping
from app.schemas import AdminCourseUpdate, AdminUserUpdate
from app.services.ai_runtime import runtime
from app.services.common import card


def _count(db: Session, model, *cond) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*cond)) or 0


def stats(db: Session) -> dict:
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=14)
    by_day = lambda model: [{"date": str(d), "count": n} for d, n in db.execute(
        select(cast(model.created_at, Date), func.count()).where(model.created_at >= since)
        .group_by(cast(model.created_at, Date)).order_by(cast(model.created_at, Date))).all()]
    top_rec = db.execute(select(M.Course.id, M.Course.title, func.count())
                         .join(M.RecommendationItem, M.RecommendationItem.course_id == M.Course.id)
                         .group_by(M.Course.id, M.Course.title).order_by(func.count().desc()).limit(10)).all()
    events = db.execute(select(M.ActivityLog.event_type, func.count()).group_by(M.ActivityLog.event_type)).all()
    levels = db.execute(select(M.Course.level, func.count()).group_by(M.Course.level)).all()
    return {
        "users": {"total": _count(db, M.User), "web": _count(db, M.User, M.User.is_dataset_user == false()),
                  "dataset": _count(db, M.User, M.User.is_dataset_user == true()),
                  "admins": _count(db, M.User, M.User.role == "admin"),
                  # người có ít nhất một chunk hồ sơ đã mã hóa (e5-base-v2) cho mô hình lai
                  "with_profile_vector": db.scalar(select(func.count(func.distinct(M.LearnerProfileChunkEmbedding.user_id)))) or 0},
        "courses": {"total": _count(db, M.Course), "active": _count(db, M.Course, M.Course.is_active == true()),
                    "by_level": [{"level": l, "count": n} for l, n in levels]},
        "interactions": {"total": _count(db, M.Interaction),
                         "web": _count(db, M.Interaction, M.Interaction.source == "web"),
                         "completed": _count(db, M.Interaction, M.Interaction.status == "completed"),
                         "not_learned": _count(db, M.Interaction, M.Interaction.status == M.NOT_LEARNED)},
        "recommendations": {"runs": _count(db, M.RecommendationRun),
                            "avg_latency_ms": db.scalar(select(func.avg(M.RecommendationRun.latency_ms))) or 0,
                            "by_day": by_day(M.RecommendationRun),
                            "top_courses": [{"id": i, "title": t, "count": n} for i, t, n in top_rec]},
        "events": [{"event_type": e, "count": n} for e, n in events],
    }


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
              "latency_ms": r.latency_ms, "created_at": r.created_at} for r, e in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": max(1, math.ceil(total / page_size))}


def system(db: Session) -> dict:
    s = get_settings()
    db_ok, db_info = ping()
    eng_ok, eng_err, manifest = True, None, None
    try:
        manifest = runtime.artifacts().manifest
    except AppError as e:
        eng_ok, eng_err = False, e.message
    reg = [{"name": r.name, "version": r.version, "file_name": r.file_name, "sha256": r.sha256, "created_at": r.created_at}
           for r in db.scalars(select(M.ModelRegistry))] if db_ok else []
    enc = runtime.encoder
    vec_diff = None
    if db_ok and eng_ok:
        # vector bge-m3 trong pgvector (mục "Similar courses") phải trùng artifact embedding
        vec_diff = vector_store.max_abs_diff_with_artifact(db, runtime.artifacts().E)
    hybrid = None
    if db_ok:
        from app.services.hybrid_service import hybrid_runtime
        from recsys.hybrid.encoder import semantic_encoder
        mv = db.scalar(select(M.RecModelVersion).where(M.RecModelVersion.is_active))
        counts = {t: db.scalar(select(func.count()).select_from(getattr(M, t))) for t in
                  ("CourseChunk", "CourseChunkEmbedding", "CourseChunkLexical", "LexicalTerm", "FusionWeight",
                   "LearnerProfileChunk", "LearnerProfileChunkEmbedding")}
        hybrid = {"active_version": mv.version if mv else None, "method": mv.method if mv else None,
                  "created_at": mv.created_at if mv else None, "bm25": {"k1": mv.bm25_k1, "b": mv.bm25_b} if mv else None,
                  "vocab_size": mv.vocab_size if mv else None, "config": mv.config if mv else None,
                  "loaded": hybrid_runtime._engine is not None, "error": hybrid_runtime.error,
                  "encoder": {"model": semantic_encoder.model_name, "ready": semantic_encoder.ready,
                              "error": semantic_encoder.error, "load_seconds": semantic_encoder.load_seconds},
                  "rows": counts}
    return {
        "hybrid": hybrid,
        "database": {"ok": db_ok, "info": db_info, "name": s.db_name, "server": f"{s.db_host}:{s.db_port}",
                     "vector_check_max_abs_diff": vec_diff},
        "engine": {"ok": eng_ok, "error": eng_err, "loaded_at": runtime.loaded_at, "manifest": manifest},
        "encoder": {"ready": enc.ready, "model": enc.model_name, "error": enc.error, "load_seconds": enc.load_seconds},
        "model_registry": reg, "server_time": time.time(),
    }
