"""Điều phối luồng gợi ý: hồ sơ + lịch sử (DB) → engine lai → giải thích → lưu lần gợi ý → API.

4 chế độ (`mode`): hybrid = Lai CombSUM · CF + từ vựng + ngữ nghĩa (mặc định); cf / lexical / semantic = 3 mô hình đi kèm,
mỗi mô hình là đúng thành phần đã dùng trong lai (CombSUM 4 CF; BM25 36 ô + hồ sơ; e5-base-v2 36 ô + hồ sơ).
"""
from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db import models as M
from app.services import hybrid_service
from app.services.common import card, courses_by_index, hidden_indexes, log_event, user_course_state
from recsys.hybrid import config as HC

log = logging.getLogger(__name__)
LEGACY_PRESETS = {"lai_tat_ca": "hybrid"}   # tham số cũ vẫn chạy được


def resolve_mode(mode: str | None) -> str:
    m = LEGACY_PRESETS.get(mode or "", mode or HC.DEFAULT_MODE)
    if m not in HC.MODES:
        raise AppError(400, "bad_mode", f"Chế độ '{mode}' không tồn tại. Chọn: {', '.join(HC.MODES)}")
    return m


def _metrics(db: Session) -> tuple[str | None, dict]:
    """Số liệu của từng chế độ ĐANG PHỤC VỤ: chế độ lai có tầng xếp hạng 2 → dùng số liệu hybrid_ltr."""
    mv = db.scalar(select(M.RecModelVersion).where(M.RecModelVersion.is_active))
    if mv is None:
        return None, {}
    m = dict(mv.metrics.get("methods", {}))
    if "hybrid_ltr" in m and (mv.config or {}).get("ranker"):
        m["hybrid"] = m["hybrid_ltr"]
    return mv.version, m


def modes(db: Session) -> list[dict]:
    """4 chế độ + kết quả đánh giá trên dữ liệu ứng dụng (val/test) và kết quả tham chiếu của notebook (coursera)."""
    version, m = _metrics(db)
    out = []
    for key, v in HC.MODES.items():
        r = m.get(key, {})
        out.append({"key": key, "label": v["label"], "notebook_name": v["notebook_name"], "default": key == HC.DEFAULT_MODE,
                    "val_ndcg10": r.get("val_ndcg10"), "test_ndcg10": r.get("test_nDCG@10"), "test_hr10": r.get("test_HR@10"),
                    "test_mrr": r.get("test_MRR"), "notebook_coursera": HC.NOTEBOOK_COURSERA.get(key),
                    "weights": {c: 1.0 for c in v["components"]},
                    "components": {c: {"label": HC.COMPONENT_LABELS[c], "group": HC.GROUP[c]} for c in v["components"]},
                    "model_version": version})
    return out


def presets(db: Session) -> list[dict]:   # tên cũ của endpoint
    return modes(db)


def recommend(db: Session, user: M.User, k: int = 10, preset: str | None = None, insights: bool = False,
              persist: bool = True, mode: str | None = None) -> dict:
    mode = resolve_mode(mode or preset)
    eng = hybrid_service.hybrid_runtime.engine(db)
    ctx = hybrid_service.build_context(db, user)
    res = eng.recommend(ctx, k=k, mode=mode, insights=insights, hidden=hidden_indexes(db))
    need = {it["idx"] for it in res["items"]}
    if insights:
        ins = res["insights"]
        for lst in (ins["ranking"], ins["filtered"], ins["learner_representation"]["history"],
                    ins["retrieval"]["by_profile"], ins["retrieval"]["by_history_semantic"],
                    *(c["top"] for c in ins["components"].values())):
            need |= {x["idx"] for x in lst}
    by_idx = courses_by_index(db, need)
    saved, status = user_course_state(db, user.id)
    for it in res["items"]:
        it["course"] = card(by_idx[it.pop("idx")], saved, status)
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

    version, m = _metrics(db)
    r = m.get(mode, {})
    res["preset"] = {"key": mode, "label": HC.MODES[mode]["label"], "val_ndcg10": r.get("val_ndcg10"),
                     "test_ndcg10": r.get("test_nDCG@10"), "weights": res["weights"]}
    res["experiment"] = {"name": HC.MODES[mode]["label"], "notebook_name": HC.MODES[mode]["notebook_name"],
                         "model_version": version, "val_ndcg10": r.get("val_ndcg10"), "test_ndcg10": r.get("test_nDCG@10"),
                         "test_hr10": r.get("test_HR@10"), "test_mrr": r.get("test_MRR"),
                         "notebook_coursera": HC.NOTEBOOK_COURSERA.get(mode)}
    if not persist:
        return res
    run = M.RecommendationRun(user_id=user.id, preset=mode, weights=json.dumps(res["weights"]),
                              n_history=res["n_history"], n_candidates=res["n_candidates"],
                              has_profile_vector=res["has_profile"], ncf_available=res["ncf_available"],
                              latency_ms=res["timings"]["total_ms"], artifact_version=eng.B.version)
    for it in res["items"]:
        run.items.append(M.RecommendationItem(
            rank=it["rank"], course_id=it["course"]["id"], score=it["score"],
            components=json.dumps({c: round(v["contribution"], 4) for c, v in it["components"].items()})))
    db.add(run)
    db.commit()
    log_event(db, user.id, "recommend", detail=f"mode={mode}; k={k}; top={[it['course']['id'] for it in res['items'][:5]]}")
    res["run_id"] = run.id
    return res


def compare(db: Session, user: M.User, k: int = 10) -> dict:
    """Cùng một người học, 4 chế độ cạnh nhau (không lưu run): thấy lai lấy gì từ từng mô hình."""
    eng = hybrid_service.hybrid_runtime.engine(db)
    ctx = hybrid_service.build_context(db, user)
    hidden = hidden_indexes(db)
    saved, status = user_course_state(db, user.id)
    res_by_mode = {mode: eng.recommend(ctx, k=k, mode=mode, hidden=hidden) for mode in HC.MODES}
    by_idx = courses_by_index(db, {it["idx"] for r in res_by_mode.values() for it in r["items"]})
    out = {}
    for mode, res in res_by_mode.items():
        out[mode] = [{"rank": it["rank"], "score": round(it["score"], 4), "groups": it["groups"],
                      "course": card(by_idx[it["idx"]], saved, status)} for it in res["items"]]
    sets = {m: {x["course"]["id"] for x in v} for m, v in out.items()}
    overlap = {m: len(sets["hybrid"] & sets[m]) for m in ("cf", "lexical", "semantic")}
    return {"k": k, "lists": out, "overlap_with_hybrid": overlap, "model_version": eng.B.version}


BENCH_ROWS = [  # (khóa trong báo cáo, tên hiển thị, nhóm)
    ("hybrid_ltr", "Hybrid + Learning-to-Rank (monotone GBDT)", "Hybrid"),
    ("hybrid", "Hybrid CombSUM · CF + Lexical + Semantic", "Hybrid"),
    ("cf_lexical", "Hybrid CombSUM · CF + Lexical", "Hybrid"),
    ("cf_semantic", "Hybrid CombSUM · CF + Semantic", "Hybrid"),
    ("cf", "CF · CombSUM of ItemKNN, BPR-MF, NCF", "CF"),
    ("itemknn", "ItemKNN", "CF"), ("bpr", "BPR-MF", "CF"), ("ncf", "NCF (NeuMF)", "CF"),
    ("semantic", "Semantic · e5-base-v2 · 36 chunk pairs + profile", "Semantic"),
    ("lexical", "Lexical · BM25 · 36 chunk pairs + profile", "Lexical"),
    ("pop", "MostPop", "Baseline"),
]


def benchmark(db: Session) -> dict:
    mv = db.scalar(select(M.RecModelVersion).where(M.RecModelVersion.is_active))
    rep = mv.metrics if mv else {}
    m = rep.get("methods", {})
    rows = []
    for key, name, group in BENCH_ROWS:
        r = m.get(key)
        if r is None:
            continue
        rows.append({"key": key, "name": name, "group": group, "val_nDCG@10": r.get("val_ndcg10"),
                     "nDCG@10": r.get("test_nDCG@10"), "HR@10": r.get("test_HR@10"), "HR@5": r.get("test_HR@5"),
                     "MRR": r.get("test_MRR"), "by_group": r.get("by_group", {}),
                     "notebook_coursera": HC.NOTEBOOK_COURSERA.get(key)})
    cat = (mv.config or {}).get("catalog", {}) if mv else {}
    n_cf = cat.get("n_cf_items") or (mv.config or {}).get("cf", {}).get("n_items") if mv else None
    src = (f"scripts/build_hybrid.py trên tập dữ liệu đánh giá ({n_cf or '?'} khóa có lượt học) – phiên bản "
           f"{mv.version if mv else '–'}")
    if cat.get("extended_from"):
        src += (f"; số liệu đo trên {n_cf} khóa có lượt học ({cat['extended_from']}) – catalog hiện tại {cat['n_items']:,} "
                "khóa chưa đo lại vì khóa mở rộng chưa có lượt học")
    return {"source": src,
            "notebook_source": HC.NOTEBOOK_SOURCE, "model_version": mv.version if mv else None,
            "protocol": "Xếp hạng mọi khóa chưa học; đáp án = khóa test của từng người; cấu hình / hệ số chọn trên val",
            "groups_n": rep.get("groups", {}), "paired": rep.get("paired", []), "methods": rows}


def history_runs(db: Session, user_id: int, limit: int = 10) -> list[dict]:
    runs = db.scalars(select(M.RecommendationRun).where(M.RecommendationRun.user_id == user_id)
                      .order_by(M.RecommendationRun.created_at.desc()).limit(limit)).all()
    return [{"id": r.id, "preset": r.preset, "created_at": r.created_at, "latency_ms": r.latency_ms,
             "n_history": r.n_history, "top": [i.course_id for i in sorted(r.items, key=lambda x: x.rank)[:5]]}
            for r in runs]
