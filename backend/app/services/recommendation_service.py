"""Điều phối luồng gợi ý: lấy dữ liệu người học từ DB → engine → lưu kết quả → trả về cho API."""
from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db import models as M
from app.core.config import get_settings
from app.services import profile_service
from app.services.llm_explainer import build_facts
from app.services.ai_runtime import runtime
from app.services.common import card, courses_by_index, log_event, user_course_state
from recsys import config as RC
from recsys.presets import DEFAULT_PRESET, PRESETS

log = logging.getLogger(__name__)


def presets() -> list[dict]:
    return [{"key": k, **v, "default": k == DEFAULT_PRESET,
             "components": {c: {"label": RC.COMPONENT_LABELS[c], "group": RC.COMPONENT_GROUP[c]} for c in v["weights"]}}
            for k, v in PRESETS.items()]


def recommend(db: Session, user: M.User, k: int = 10, preset: str = DEFAULT_PRESET, insights: bool = False,
              persist: bool = True) -> dict:
    if preset not in PRESETS:
        raise AppError(400, "bad_preset", f"Cấu hình '{preset}' không tồn tại")
    eng = runtime.engine(db)
    ctx = profile_service.build_context(db, user)
    by_idx = courses_by_index(db)
    hidden = {i for i, c in by_idx.items() if not c.is_active}
    res = eng.recommend(ctx, k=k, weights=PRESETS[preset]["weights"], insights=insights, hidden=hidden)
    saved, status = user_course_state(db, user.id)

    facts = {}
    for it in res["items"]:
        course = by_idx[it.pop("idx")]
        it["course"] = card(course, saved, status)
        facts[it["rank"]] = build_facts(it, course, ctx.career_goal, ctx.interests)
    if insights:
        ins = res["insights"]
        def attach(lst):
            for x in lst:
                x["id"] = by_idx[x["idx"]].id
        for key in ("ranking", "filtered"):
            attach(ins[key])
        attach(ins["learner_representation"]["history"])
        attach(ins["retrieval"]["by_profile"])
        attach(ins["retrieval"]["by_history_semantic"])
        for c in ins["components"].values():
            attach(c["top"])

    s = get_settings()
    # frontend chỉ gọi endpoint giải thích LLM khi có run_id (persist) và tính năng đang bật
    res["llm_explanations"] = {"enabled": bool(persist and s.llm_ready and res["items"]),
                               "batch_size": s.llm_batch_size, "model": s.gemini_model if s.llm_ready else None}
    res["preset"] = {"key": preset, **PRESETS[preset]}
    res["experiment"] = {"name": PRESETS[DEFAULT_PRESET]["label"], "notebook_name": RC.ENSEMBLE.name,
                         "val_ndcg10": RC.ENSEMBLE.val_ndcg10,
                         "test_ndcg10": RC.ENSEMBLE.test_ndcg10, "test_hr10": RC.ENSEMBLE.test_hr10,
                         "test_mrr": RC.ENSEMBLE.test_mrr}
    if not persist:
        return res
    run = M.RecommendationRun(user_id=user.id, preset=preset, weights=json.dumps(res["weights"]),
                              n_history=res["n_history"], n_candidates=res["n_candidates"],
                              has_profile_vector=res["has_profile_vector"], ncf_available=res["ncf_available"],
                              latency_ms=res["timings"]["total_ms"], artifact_version=eng.art.manifest.get("version", "?"))
    for it in res["items"]:
        run.items.append(M.RecommendationItem(
            rank=it["rank"], course_id=it["course"]["id"], score=it["score"],
            components=json.dumps({c: round(v["contribution"], 4) for c, v in it["components"].items()}),
            facts=json.dumps(facts[it["rank"]], ensure_ascii=False)))
    db.add(run)
    db.commit()
    log_event(db, user.id, "recommend", detail=f"preset={preset}; k={k}; top={[it['course']['id'] for it in res['items'][:5]]}")
    res["run_id"] = run.id
    return res


def history_runs(db: Session, user_id: int, limit: int = 10) -> list[dict]:
    runs = db.scalars(select(M.RecommendationRun).where(M.RecommendationRun.user_id == user_id)
                      .order_by(M.RecommendationRun.created_at.desc()).limit(limit)).all()
    return [{"id": r.id, "preset": r.preset, "created_at": r.created_at, "latency_ms": r.latency_ms,
             "n_history": r.n_history, "top": [i.course_id for i in sorted(r.items, key=lambda x: x.rank)[:5]]}
            for r in runs]
