"""Hồ sơ người học và biểu diễn ngữ nghĩa của hồ sơ."""
from __future__ import annotations

import html
import logging
import re
from datetime import datetime, timezone

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as M
from app.db import vector_store
from app.schemas import ProfileIn
from app.services.ai_runtime import runtime
from app.services.common import log_event
from recsys import config as RC
from recsys.components import profile_text
from recsys.engine import UserContext, split_list

log = logging.getLogger(__name__)

COMPLETENESS_FIELDS = (
    ("field_of_study", "Field of Study"), ("interests", "Interests"), ("career_goal", "Career Goal"),
    ("history", "Completed Courses"),
)


def to_vec(v) -> np.ndarray | None:
    """Giá trị cột pgvector (numpy array) -> float32; None nếu chưa có vector."""
    return None if v is None else np.asarray(v, dtype=np.float32)


def get_or_create(db: Session, user: M.User) -> M.LearnerProfile:
    p = db.get(M.LearnerProfile, user.id)
    if p is None:
        p = M.LearnerProfile(user_id=user.id)
        db.add(p)
        db.commit()
        db.refresh(p)
    return p


def ensure_vectors(db: Session, p: M.LearnerProfile) -> M.LearnerProfile:
    """Mã hóa hồ sơ (3 trường như notebook) và mục tiêu nghề nghiệp nếu chưa có / đã thay đổi."""
    text = profile_text(p.field_of_study, p.interests, p.career_goal)
    stale = (text or None) != p.profile_text or p.vector_model != RC.EMBED_MODEL
    need_profile = bool(text) and (p.profile_vector is None or stale)
    need_career = bool(p.career_goal) and (p.career_vector is None or stale)
    if not text:
        if p.profile_vector is not None or p.profile_text:
            p.profile_text, p.profile_vector, p.career_vector = None, None, None
            db.commit()
        return p
    if not (need_profile or need_career):
        return p
    texts = [text] + ([f"Career goal: {p.career_goal}."] if p.career_goal else [])
    E = runtime.encode(texts)
    p.profile_text = text
    p.profile_vector = E[0].astype(np.float32)
    p.career_vector = E[1].astype(np.float32) if p.career_goal else None
    p.vector_model, p.vector_dim = RC.EMBED_MODEL, int(E.shape[1])
    p.vector_updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    log.info("Đã mã hóa hồ sơ user %s (%d chiều)", p.user_id, E.shape[1])
    return p


def history(db: Session, user_id: int) -> list[tuple[str, str]]:
    """Lịch sử dùng cho gợi ý: chỉ các lượt "đã học" (in_progress / completed); bỏ qua not_learned."""
    rows = db.execute(select(M.Course.course_key, M.Interaction.interaction_date)
                      .join(M.Course, M.Course.id == M.Interaction.course_id)
                      .where(M.Interaction.user_id == user_id,
                             M.Interaction.status.in_(M.LEARNED_STATUSES))).all()
    return [(k, d.isoformat()) for k, d in rows]


_WS = re.compile(r"\s+")


def normalize_skill(raw: str | None) -> str | None:
    """Chuẩn hóa một nhãn kỹ năng: giải mã HTML, gộp khoảng trắng, bỏ dấu câu thừa ở hai đầu."""
    if not isinstance(raw, str):
        return None
    x = _WS.sub(" ", html.unescape(raw)).strip().strip(".,;:|-–").strip()
    return x or None


def knowledge_skills(db: Session, user_id: int) -> dict:
    """Knowledge & Skills = hợp các kỹ năng `ky_nang_dat_duoc` (cột courses.skills_text) của mọi khóa ĐÃ HỌC.

    - "Đã học" = interactions.status ∈ LEARNED_STATUSES (in_progress, completed), cùng định nghĩa với lịch sử gợi ý.
    - Tách theo ';', chuẩn hóa, gộp trùng không phân biệt hoa thường (giữ cách viết gặp nhiều nhất).
    - Khóa có ky_nang_dat_duoc null / rỗng được đếm riêng, không sinh kỹ năng.
    """
    rows = db.execute(select(M.Course.id, M.Course.title, M.Course.skills_text, M.Interaction.status)
                      .join(M.Interaction, M.Interaction.course_id == M.Course.id)
                      .where(M.Interaction.user_id == user_id, M.Interaction.status.in_(M.LEARNED_STATUSES))
                      .order_by(M.Interaction.interaction_date, M.Course.id)).all()
    agg: dict[str, dict] = {}
    no_skill = 0
    for cid, title, raw, status in rows:
        names = [n for n in (normalize_skill(x) for x in split_list(raw)) if n]
        if not names:
            no_skill += 1
            continue
        seen_here: set[str] = set()
        for n in names:
            key = n.casefold()
            if key in seen_here:
                continue
            seen_here.add(key)
            a = agg.setdefault(key, {"variants": {}, "courses": []})
            a["variants"][n] = a["variants"].get(n, 0) + 1
            a["courses"].append({"id": cid, "title": title, "status": status})
    out = []
    for a in agg.values():
        name = max(a["variants"].items(), key=lambda kv: (kv[1], kv[0]))[0]
        out.append({"name": name, "n_courses": len(a["courses"]),
                    "completed": any(c["status"] == "completed" for c in a["courses"]), "courses": a["courses"]})
    out.sort(key=lambda x: (-x["n_courses"], x["name"].casefold()))
    return {"source": "courses.ky_nang_dat_duoc", "skills": out, "n_skills": len(out),
            "n_learned_courses": len(rows), "n_courses_without_skills": no_skill}


def build_context(db: Session, user: M.User) -> UserContext:
    p = ensure_vectors(db, get_or_create(db, user))
    # Kỹ năng hiện có = Knowledge & Skills tổng hợp từ khóa đã học (không dùng kỹ năng tự khai báo).
    known = [s["name"] for s in knowledge_skills(db, user.id)["skills"]]
    return UserContext(
        history=history(db, user.id), profile_text=p.profile_text or "", profile_vec=to_vec(p.profile_vector),
        career_goal=p.career_goal, career_vec=to_vec(p.career_vector),
        dataset_user_id=user.dataset_user_id if user.is_dataset_user else None,
        interests=split_list(p.interests), current_skills=known,
    )


def serialize(db: Session, user: M.User) -> dict:
    p = get_or_create(db, user)
    know = knowledge_skills(db, user.id)
    n_hist = know["n_learned_courses"]
    filled = {
        "field_of_study": bool(p.field_of_study), "interests": bool(p.interests), "career_goal": bool(p.career_goal),
        "history": n_hist > 0,
    }
    return {
        "field_of_study": p.field_of_study, "interests": split_list(p.interests), "career_goal": p.career_goal,
        "learning_history_note": p.learning_history_note,
        "knowledge": know,
        "onboarding_completed": p.onboarding_completed, "profile_text": p.profile_text,
        "has_vector": p.profile_vector is not None, "vector_model": p.vector_model, "vector_dim": p.vector_dim,
        "vector_updated_at": p.vector_updated_at,
        "completeness": round(100 * sum(filled.values()) / len(filled)),
        "missing_fields": [lab for key, lab in COMPLETENESS_FIELDS if not filled[key]],
        "updated_at": p.updated_at, "n_history": n_hist,
    }


def update(db: Session, user: M.User, data: ProfileIn) -> dict:
    p = get_or_create(db, user)
    p.field_of_study = (data.field_of_study or "").strip() or None
    p.interests = "; ".join(data.interests) or None
    p.career_goal = (data.career_goal or "").strip() or None
    p.learning_history_note = (data.learning_history_note or "").strip() or None
    if data.onboarding_completed is not None:
        p.onboarding_completed = data.onboarding_completed
    db.commit()
    ensure_vectors(db, p)
    log_event(db, user.id, "profile_update", detail=p.profile_text)
    return serialize(db, user)


def representation(db: Session, user: M.User) -> dict:
    p = ensure_vectors(db, get_or_create(db, user))
    v = to_vec(p.profile_vector)
    if v is None:
        return {"profile_text": None, "has_vector": False, "model": RC.EMBED_MODEL, "dim": 0, "norm": 0.0,
                "preview": [], "nearest": [], "instruction": RC.PROFILE_INSTRUCTION}
    near = vector_store.nearest_courses(db, v, 8, only_active=False)  # pgvector cosine
    return {
        "profile_text": p.profile_text, "has_vector": True, "model": RC.EMBED_MODEL, "dim": int(v.shape[0]),
        "norm": float(np.linalg.norm(v)), "preview": [float(x) for x in v[:32]],
        "instruction": RC.PROFILE_INSTRUCTION, "updated_at": p.vector_updated_at,
        "nearest": [{"id": c.id, "title": c.title, "level": c.level, "cosine": s} for c, s in near],
    }
