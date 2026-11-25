"""Kiểm thử thủ công: khóa học cuối cùng của người học (đã chuyển sang not_learned) có được gợi ý lại không.

Dùng chung cho `scripts/manual_rec_test.py` và endpoint `GET /api/admin/manual-test`.
Không ghi recommendation_runs / activity_logs (chỉ đọc), không thay đổi thuật toán: gọi đúng
`RecommenderEngine.recommend` với cấu hình mặc định như trang "Recommended Courses".
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import models as M
from app.services import profile_service
from app.services.ai_runtime import runtime
from recsys import config as RC
from recsys.presets import DEFAULT_PRESET, PRESETS


def evaluate_case(db: Session, user_id: int, course_id: int, top_n: int = 10) -> dict:
    user, course = db.get(M.User, user_id), db.get(M.Course, course_id)
    if user is None or course is None:
        return {"user_id": user_id, "course_id": course_id, "error": "Không tìm thấy user hoặc course trong database"}
    it = db.scalar(select(M.Interaction).where(M.Interaction.user_id == user_id, M.Interaction.course_id == course_id))
    eng = runtime.engine(db)
    ctx = profile_service.build_context(db, user)
    by_idx = {c.vector_index: c for c in db.scalars(select(M.Course))}
    hidden = {i for i, c in by_idx.items() if not c.is_active}
    # k = toàn bộ catalog để biết thứ hạng đầy đủ sau tái xếp hạng (Top-N chỉ là n phần tử đầu)
    res = eng.recommend(ctx, k=eng.n, weights=PRESETS[DEFAULT_PRESET]["weights"], hidden=hidden)
    target = course.vector_index
    item = next((x for x in res["items"] if x["idx"] == target), None)
    in_history = any(k == course.course_key for k, _ in ctx.history)
    # vị trí trước tái xếp hạng + lý do bị loại (nếu có) – chạy thêm 1 lần với insights để lấy danh sách bị loại
    filt = None
    if item is None and not in_history:
        ins = eng.recommend(ctx, k=top_n, weights=PRESETS[DEFAULT_PRESET]["weights"], hidden=hidden, insights=True)
        filt = next((f for f in ins["insights"]["filtered"] if f["idx"] == target), None)
    top = [{"rank": x["rank"], "course_id": by_idx[x["idx"]].id, "title": by_idx[x["idx"]].title,
            "score": round(x["score"], 4)} for x in res["items"][:top_n]]
    last_learned = profile_service.history(db, user_id)
    last_learned.sort(key=lambda t: (t[1], t[0]))
    return {
        "user_id": user.id, "email": user.email, "dataset_user_id": user.dataset_user_id,
        "course_id": course.id, "course_key": course.course_key, "course_title": course.title,
        "course_series": course.series, "course_series_order": course.series_order,
        "interaction": None if it is None else {
            "status": it.status, "date": it.interaction_date.isoformat(), "source": it.source,
            "dataset_split": it.dataset_split, "rating": it.rating},
        "treated_as_learned": in_history,
        "n_history": res["n_history"], "n_candidates": res["n_candidates"],
        "top_n": top_n,
        "in_top_n": bool(item and item["rank"] <= top_n),
        "rank": item["rank"] if item else None,
        "position_before_rerank": item["position_before_rerank"] if item else (filt["position"] if filt else None),
        "filtered_reason": filt["reason"] if filt else None,
        "score": round(item["score"], 4) if item else None,
        "components": None if item is None else {
            c: {"label": RC.COMPONENT_LABELS[c], "raw": round(v["raw"], 4), "z": round(v["z"], 3),
                "contribution": round(v["contribution"], 3)} for c, v in item["components"].items()},
        "reasons": [r["text"] for r in item["reasons"]] if item else [],
        "active_components": [RC.COMPONENT_LABELS[c] for c in res["active_components"]],
        "ncf_available": res["ncf_available"], "has_profile_vector": res["has_profile_vector"],
        "top": top,
        "current_last_learned_course_key": last_learned[-1][0] if last_learned else None,
    }


def report(db: Session) -> dict:
    s = get_settings()
    cases = s.manual_test_cases
    return {
        "enabled": s.recommendation_test_enabled, "top_n": s.recommendation_test_top_n,
        "preset": DEFAULT_PRESET,
        "cases": [{"case": n, **evaluate_case(db, u, c, s.recommendation_test_top_n)} for n, u, c in cases]
        if s.recommendation_test_enabled else [],
    }
