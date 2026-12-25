"""Điều phối luồng gợi ý: hồ sơ + lịch sử (DB) → engine lai → giải thích → lưu lần gợi ý → API.

4 chế độ (`mode`): hybrid = công thức λ · Markov + BGE-M3 + BM25 (BaoCao54_Final_can_bang.ipynb, mục 3b – mặc định);
markov / semantic / lexical = đúng 3 thành phần của công thức (chế độ CF · NCF đã gỡ 18/12/2026).
"""
from __future__ import annotations

import logging
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db import models as M
from app.services import hybrid_service
from app.services.common import card, courses_by_index, hidden_indexes, learner_counts, log_event, user_course_state
from recsys.hybrid import config as HC

log = logging.getLogger(__name__)
LEGACY_PRESETS = {"lai_tat_ca": "hybrid"}   # tham số cũ vẫn chạy được


def resolve_mode(mode: str | None) -> str:
    m = LEGACY_PRESETS.get(mode or "", mode or HC.DEFAULT_MODE)
    if m not in HC.MODES:
        raise AppError(400, "bad_mode", f"Chế độ '{mode}' không tồn tại. Chọn: {', '.join(HC.MODES)}")
    return m


def _metrics(db: Session) -> tuple[str | None, dict]:
    """Số liệu của từng chế độ đang phục vụ (giao thức notebook, logs/hybrid_eval_*.json của build_hybrid)."""
    mv = db.scalar(select(M.RecModelVersion).where(M.RecModelVersion.is_active))
    if mv is None:
        return None, {}
    return mv.version, dict(mv.metrics.get("methods", {}))


def modes(db: Session) -> list[dict]:
    """4 chế độ + kết quả đánh giá (val/test) và kết quả tham chiếu in trong output của notebook."""
    version, m = _metrics(db)
    out = []
    for key, v in HC.MODES.items():
        r = m.get(key, {})
        out.append({"key": key, "label": v["label"], "notebook_name": v["notebook_name"], "default": key == HC.DEFAULT_MODE,
                    "val_ndcg10": r.get("val_ndcg10"), "test_ndcg10": r.get("test_nDCG@10"), "test_hr10": r.get("test_HR@10"),
                    "test_mrr": r.get("test_MRR"), "notebook_reference": HC.NOTEBOOK_REFERENCE.get(key),
                    "weights": {c: 1.0 for c in v["components"]} if key != "hybrid" else None,
                    "components": {c: {"label": HC.COMPONENT_LABELS[c], "group": HC.GROUP[c]} for c in v["components"]},
                    "model_version": version})
    return out


def presets(db: Session) -> list[dict]:   # tên cũ của endpoint
    return modes(db)


def recommend(db: Session, user: M.User, k: int = 10, preset: str | None = None,
              persist: bool = True, mode: str | None = None) -> dict:
    mode = resolve_mode(mode or preset)
    clock = time.perf_counter
    t0 = clock()
    eng = hybrid_service.hybrid_runtime.engine(db)            # kiểm tra phiên bản / lượt học mới (có thể nạp lại)
    t1 = clock()
    ctx = hybrid_service.build_context(db, user)               # đọc lịch sử + hồ sơ từ DB
    hidden = hidden_indexes(db)
    t2 = clock()
    res = eng.recommend(ctx, k=k, mode=mode, hidden=hidden)
    t3 = clock()
    need = {it["idx"] for it in res["items"]}
    # Khóa nguồn trong bằng chứng: cần id DB để giao diện liên kết tới trang khóa học.
    refs = [r["evidence"] for it in res["items"] for r in it["reasons"] if (r.get("evidence") or {}).get("from_idx") is not None]
    need |= {e["from_idx"] for e in refs}
    by_idx = courses_by_index(db, need)
    saved, status = user_course_state(db, user.id)
    cnt = learner_counts(db, [c.id for c in by_idx.values()])
    for it in res["items"]:
        it["course"] = card(by_idx[it.pop("idx")], saved, status, cnt)
    for e in {id(e): e for e in refs}.values():       # các lý do có thể dùng chung một dict bằng chứng
        e["from_id"] = by_idx[e.pop("from_idx")].id

    version, m = _metrics(db)
    r = m.get(mode, {})
    res["timings"] = {"runtime_ms": (t1 - t0) * 1000, "context_ms": (t2 - t1) * 1000, **res["timings"],
                      "post_ms": (clock() - t3) * 1000}
    res["preset"] = {"key": mode, "label": HC.MODES[mode]["label"], "val_ndcg10": r.get("val_ndcg10"),
                     "test_ndcg10": r.get("test_nDCG@10"), "weights": res["weights"]}
    res["experiment"] = {"name": HC.MODES[mode]["label"], "notebook_name": HC.MODES[mode]["notebook_name"],
                         "model_version": version, "val_ndcg10": r.get("val_ndcg10"), "test_ndcg10": r.get("test_nDCG@10"),
                         "test_hr10": r.get("test_HR@10"), "test_mrr": r.get("test_MRR"),
                         "notebook_reference": HC.NOTEBOOK_REFERENCE.get(mode)}
    if not persist:
        return res
    run = M.RecommendationRun(user_id=user.id, preset=mode, weights=res["weights"],
                              n_history=res["n_history"], n_candidates=res["n_candidates"],
                              has_profile_vector=res["has_profile"], ncf_available=res["ncf_available"],
                              latency_ms=res["timings"]["total_ms"], artifact_version=eng.B.version,
                              timings={k_: round(float(v), 3) for k_, v in res["timings"].items()})
    for it in res["items"]:
        run.items.append(M.RecommendationItem(
            rank=it["rank"], course_id=it["course"]["id"], score=it["score"],
            components={c: round(v["contribution"], 4) for c, v in it["components"].items()}))
    db.add(run)
    db.commit()
    log_event(db, user.id, "recommend", detail=f"mode={mode}; k={k}; top={[it['course']['id'] for it in res['items'][:5]]}")
    res["run_id"] = run.id
    return res


def compare(db: Session, user: M.User, k: int = 10) -> dict:
    """Tab Compare: cùng một người học, các chế độ cạnh nhau (không lưu run) + bảng "λ formula · z-score blend" – cùng
    phép tính, cùng thứ tự, cùng hạng #r và cùng cách hiện điểm với danh sách Hybrid / panel Why this course."""
    eng = hybrid_service.hybrid_runtime.engine(db)
    ctx = hybrid_service.build_context(db, user)
    hidden = hidden_indexes(db)
    saved, status = user_course_state(db, user.id)
    X = eng.compute(ctx)
    res_by_mode = {mode: eng.recommend(ctx, k=k, mode=mode, hidden=hidden, precomputed=X, trace=(mode == "hybrid"))
                   for mode in HC.MODES}
    hyb = res_by_mode["hybrid"]
    ranking = hyb["trace"]["ranking"]
    by_idx = courses_by_index(db, {it["idx"] for r in res_by_mode.values() for it in r["items"]} | {x["idx"] for x in ranking})
    why_score = {it["idx"]: it["why"][0]["text"] for it in hyb["items"] if it.get("why")}
    for x in ranking:
        x["id"] = by_idx[x["idx"]].id
        x["why_score"] = why_score.get(x["idx"])        # đúng câu "Xếp hạng" của panel Why this course
    out = {}
    cnt = learner_counts(db, [c.id for c in by_idx.values()])
    for mode, res in res_by_mode.items():
        out[mode] = [{"rank": it["rank"], "score": round(it["score"], 4), "groups": it["groups"],
                      "course": card(by_idx[it["idx"]], saved, status, cnt)} for it in res["items"]]
    sets = {m: {x["course"]["id"] for x in v} for m, v in out.items()}
    overlap = {m: len(sets["hybrid"] & sets[m]) for m in HC.MODES if m != "hybrid"}
    # bảng "λ formula · z-score blend": mọi khóa chưa học theo thứ tự điểm Hybrid đến khóa cuối của Top-K – z của 3
    # thành phần trong công thức, điểm (cùng số chữ số thập phân với panel Why) và kết quả sau luật
    return {"k": k, "lists": out, "overlap_with_hybrid": overlap, "model_version": eng.B.version,
            "ranking": ranking, "decimals": hyb["trace"]["decimals"], "popularity_only": hyb["popularity_only"],
            "formula": hyb["formula"], "weights": hyb["weights"], "z_norm": hyb.get("z_norm")}


def history_runs(db: Session, user_id: int, limit: int = 10) -> list[dict]:
    runs = db.scalars(select(M.RecommendationRun).where(M.RecommendationRun.user_id == user_id)
                      .order_by(M.RecommendationRun.created_at.desc()).limit(limit)).all()
    return [{"id": r.id, "preset": r.preset, "created_at": r.created_at, "latency_ms": r.latency_ms,
             "n_history": r.n_history, "top": [i.course_id for i in sorted(r.items, key=lambda x: x.rank)[:5]]}
            for r in runs]
