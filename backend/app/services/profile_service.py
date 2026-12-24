"""Hồ sơ người học và biểu diễn ngữ nghĩa của hồ sơ."""
from __future__ import annotations

import html
import logging
import re

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db import models as M
from app.schemas import ProfileIn
from app.services import hybrid_service, taxonomy_service
from app.services.common import courses_by_index, log_event
from recsys.components import profile_text
from recsys.text import split_list

log = logging.getLogger(__name__)

COMPLETENESS_FIELDS = (
    ("field_of_study", "Field of Study"), ("interests", "Interests"), ("career_goal", "Career Goal"),
    ("history", "Completed Courses"),
)


def summary_text(db: Session, p: M.LearnerProfile) -> str:
    """Câu tóm tắt hồ sơ: mọi ngành / mục tiêu nghề đã chọn, nối bằng '; ' (một lựa chọn → như trước)."""
    fields, careers = taxonomy_service.choice_titles(p, db)
    return profile_text("; ".join(fields) or None, p.interests, "; ".join(careers) or None)


def get_or_create(db: Session, user: M.User) -> M.LearnerProfile:
    p = db.get(M.LearnerProfile, user.id)
    if p is None:
        p = M.LearnerProfile(user_id=user.id)
        db.add(p)
        db.commit()
        db.refresh(p)
    return p


def history(db: Session, user_id: int) -> list[tuple[str, str]]:
    """Lịch sử dùng cho gợi ý: chỉ các lượt "đã học" (completed); bỏ qua not_learned."""
    rows = db.execute(select(M.Course.course_key, M.Interaction.interaction_date)
                      .join(M.Course, M.Course.id == M.Interaction.course_id)
                      .where(M.Interaction.user_id == user_id,
                             M.Interaction.status.in_(M.LEARNED_STATUSES))
                      .order_by(M.Interaction.interaction_date, M.Interaction.id)).all()   # cùng ngày → thứ tự ghi (như build / Markov)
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

    - "Đã học" = interactions.status ∈ LEARNED_STATUSES (completed), cùng định nghĩa với lịch sử gợi ý.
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


def serialize(db: Session, user: M.User) -> dict:
    p = get_or_create(db, user)
    know = knowledge_skills(db, user.id)
    n_hist = know["n_learned_courses"]
    fields, careers = taxonomy_service.choice_titles(p, db)
    filled = {
        "field_of_study": bool(fields), "interests": bool(p.interests), "career_goal": bool(careers),
        "history": n_hist > 0,
    }
    return {
        "field_of_study": p.field_of_study, "fields_of_study": fields,
        "interests": split_list(p.interests),
        "career_goal": p.career_goal, "career_goals": careers,
        "taxonomy": taxonomy_service.profile_view(db, p),
        "knowledge": know,
        "onboarding_completed": p.onboarding_completed, "profile_text": summary_text(db, p) or None,
        **_chunk_status(db, user.id),
        "completeness": round(100 * sum(filled.values()) / len(filled)),
        "missing_fields": [lab for key, lab in COMPLETENESS_FIELDS if not filled[key]],
        "updated_at": p.updated_at, "n_history": n_hist,
    }


def update(db: Session, user: M.User, data: ProfileIn) -> dict:
    p = get_or_create(db, user)
    # Ngành → CIP 2020, mục tiêu → O*NET-SOC 2019 (mỗi loại 1…5 lựa chọn): kiểm HẾT trước, lỗi 422 nếu một lựa chọn
    # không thuộc danh mục → không ghi gì
    T = taxonomy_service
    if data.fields is not None:
        f_items = [x.model_dump() for x in data.fields]
        f_err = lambda n, w: f"fields[{n}]"  # noqa: E731
    else:                                    # API cũ: một ngành
        f_items = T.legacy_field_items(data.field_cip_code, data.field_of_study, data.field_input, data.field_match)
        f_err = lambda n, w: "field_cip_code" if w == "code" else "field_of_study"  # noqa: E731
    if data.careers is not None:
        c_items = [x.model_dump() for x in data.careers]
        c_err = lambda n, w: f"careers[{n}]"  # noqa: E731
    else:                                    # API cũ: một nghề
        c_items = T.legacy_career_items(db, data.career_onet_code, data.career_soc_major, data.career_goal,
                                        data.career_input, data.career_match)
        c_err = lambda n, w: "career_onet_code" if w == "code" else "career_goal"  # noqa: E731
    fields = T.resolve_choices(db, p, "field", f_items, f_err)
    careers = T.resolve_choices(db, p, "career", c_items, c_err)
    T.write_choices(db, p, "field", fields)
    T.write_choices(db, p, "career", careers)
    p.interests = "; ".join(data.interests) or None
    if data.onboarding_completed is not None:
        p.onboarding_completed = data.onboarding_completed
    db.commit()
    # chunk hồ sơ + vector BGE-M3 cho mô hình lai (chỉ mã hóa chunk đã đổi). Bộ mã hóa chưa sẵn sàng →
    # chunk vẫn được lưu, vector sẽ được mã hóa ở lần gợi ý kế tiếp (hybrid_service.build_context).
    try:
        hybrid_service.sync_profile_chunks(db, user.id)
    except AppError as e:
        db.rollback()
        log.warning("Chưa mã hóa được chunk hồ sơ của user %s: %s", user.id, e.message)
    log_event(db, user.id, "profile_update", detail=summary_text(db, p) or None)
    return serialize(db, user)


def _chunk_status(db: Session, user_id: int) -> dict:
    from recsys.hybrid import config as HC
    rows = db.execute(select(M.LearnerProfileChunk.chunk_key, M.LearnerProfileChunkEmbedding.created_at)
                      .outerjoin(M.LearnerProfileChunkEmbedding,
                                 (M.LearnerProfileChunkEmbedding.user_id == M.LearnerProfileChunk.user_id)
                                 & (M.LearnerProfileChunkEmbedding.chunk_key == M.LearnerProfileChunk.chunk_key))
                      .where(M.LearnerProfileChunk.user_id == user_id)).all()
    done = [t for _, t in rows if t is not None]
    return {"has_vector": bool(done), "vector_model": HC.SEM_MODEL if done else None,
            "vector_dim": HC.SEM_DIM if done else None, "vector_updated_at": max(done) if done else None,
            "profile_chunks": [k for k, _ in rows]}


def representation(db: Session, user: M.User) -> dict:
    """Biểu diễn hồ sơ của mô hình lai: mỗi trường là một chunk, mã hóa riêng bằng BGE-M3; khóa gần nhất theo trung bình
    cosine giữa các chunk hồ sơ và 6 chunk của khóa (engine.profile_similarity)."""
    from recsys.hybrid import config as HC
    from recsys.hybrid.engine import HybridContext
    texts, vecs = hybrid_service.sync_profile_chunks(db, user.id)
    base = {"model": HC.SEM_MODEL, "instruction": HC.SEM_PREFIX,
            "profile_text": summary_text(db, get_or_create(db, user)) or None}
    if not vecs:
        return {**base, "has_vector": False, "dim": 0, "norm": 0.0, "preview": [], "nearest": [], "chunks": []}
    eng = hybrid_service.hybrid_runtime.engine(db)
    sem = eng.profile_similarity(HybridContext(profile_chunks=texts, profile_vecs=vecs))
    if sem is None:
        return {**base, "has_vector": False, "dim": 0, "norm": 0.0, "preview": [], "nearest": [], "chunks": []}
    top = np.argsort(-sem)[:8]
    by_idx = courses_by_index(db, top)
    first = next(iter(vecs.values()))
    return {**base, "has_vector": True, "dim": int(first.shape[0]), "norm": float(np.linalg.norm(first)),
            "preview": [float(x) for x in first[:32]], "updated_at": _chunk_status(db, user.id)["vector_updated_at"],
            "chunks": [{"key": k, "label": HC.LABEL[k], "text": texts[k], "dim": int(vecs[k].shape[0]),
                        "preview": [float(x) for x in vecs[k][:16]]}
                       for k in HC.PROFILE_KEYS + HC.PROFILE_VARIANT_KEYS if k in vecs],
            "nearest": [{"id": by_idx[int(i)].id, "title": by_idx[int(i)].title, "level": by_idx[int(i)].level,
                         "cosine": float(sem[i])} for i in top]}
