"""Số đo hiệu suất cho trang Admin › Performance.

Ba nguồn, đều là số đo THẬT của tiến trình đang chạy (không có số ước lượng):

1. ``recommendation_runs.timings`` – mỗi lần gợi ý ghi thời gian từng bước (recommendation_service.recommend):
   kiểm tra engine, đọc DB, Markov, 54 ô BM25 / BGE-M3, XGBoost, z-score, ghép λ + lọc, tạo câu Why.
   ``rank_ms`` = thời gian xếp hạng của engine, KHÔNG gồm tạo câu Why (SHAP, bằng chứng).
2. ``REQUESTS`` – vòng đệm thời gian xử lý mọi request /api (middleware trong app/main.py), chỉ trong RAM,
   mất khi khởi động lại.
3. ``benchmark()`` – admin bấm chạy: đo engine ngay lúc đó trên vài kiểu người học (trống, chỉ hồ sơ, 1 / 5 / 10 / 30
   khóa đã học), mỗi kiểu lặp n lần, lấy trung vị.
"""
from __future__ import annotations

import os
import platform
import statistics
import sys
import threading
import time
from collections import deque
from dataclasses import replace
from datetime import datetime, timezone

import numpy as np
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db import models as M
from app.services import hybrid_service
from app.services.common import hidden_indexes
from recsys.hybrid.engine import HybridContext

STARTED_AT = time.time()
# (thời điểm epoch, method, route mẫu, status, ms). 3.000 request gần nhất; không ghi các lần trang Performance tự hỏi.
REQUESTS: deque[tuple[float, str, str, int, float]] = deque(maxlen=3000)
_SKIP_PREFIX = "/api/admin/performance"
_lock = threading.Lock()

# Các bước của một lần gợi ý, theo đúng thứ tự thực hiện (khóa trong recommendation_runs.timings).
STEPS = ("runtime_ms", "context_ms", "markov_ms", "lexical_cells_ms", "lexical_xgb_ms", "semantic_cells_ms",
         "semantic_xgb_ms", "zscore_ms", "fusion_ms", "rerank_ms", "explain_ms", "post_ms")
HISTORY_BUCKETS = ((0, 0, "0"), (1, 3, "1–3"), (4, 9, "4–9"), (10, 29, "10–29"), (30, 10**9, "30+"))


def record(method: str, route: str, status: int, ms: float) -> None:
    if method == "OPTIONS" or route.startswith(_SKIP_PREFIX):
        return
    with _lock:
        REQUESTS.append((time.time(), method, route, status, ms))


def _p(xs: list[float], q: float) -> float | None:
    return round(float(np.percentile(xs, q)), 2) if xs else None


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


# ------------------------------------------------------------------ 1. các lần gợi ý gần đây
def _runs(db: Session, limit: int) -> list[dict]:
    R = M.RecommendationRun
    rows = db.execute(select(R.id, R.created_at, R.preset, R.n_history, R.has_profile_vector, R.timings)
                      .where(R.timings.is_not(None)).order_by(R.id.desc()).limit(limit)).all()
    out = []
    for r in reversed(rows):
        t = r.timings or {}
        out.append({"id": r.id, "created_at": r.created_at, "mode": r.preset, "n_history": r.n_history,
                    "has_profile": r.has_profile_vector, "rank_ms": t.get("rank_ms"),
                    "request_ms": round(sum(float(t.get(k, 0)) for k in ("runtime_ms", "context_ms", "total_ms", "post_ms")), 2),
                    "steps": {k: round(float(t.get(k, 0)), 2) for k in STEPS}})
    return out


def _summary(db: Session, runs: list[dict]) -> dict:
    R = M.RecommendationRun
    since = lambda h: db.scalar(select(func.count()).select_from(R).where(R.created_at >= M.NOW - text(f"interval '{h} hours'")))
    rank = [r["rank_ms"] for r in runs if r["rank_ms"] is not None]
    explain = [r["steps"]["explain_ms"] for r in runs]
    data = [r["steps"]["runtime_ms"] + r["steps"]["context_ms"] for r in runs]
    req = [r["request_ms"] for r in runs]
    return {"window": len(runs), "rank_p50": _p(rank, 50), "rank_p95": _p(rank, 95), "explain_p50": _p(explain, 50),
            "explain_p95": _p(explain, 95), "data_p50": _p(data, 50), "data_p95": _p(data, 95),
            "request_p50": _p(req, 50), "request_p95": _p(req, 95),
            "runs_1h": since(1), "runs_24h": since(24), "runs_total": db.scalar(select(func.count()).select_from(R))}


def _by_history(runs: list[dict]) -> list[dict]:
    out = []
    for lo, hi, label in HISTORY_BUCKETS:
        xs = [r["rank_ms"] for r in runs if lo <= r["n_history"] <= hi and r["rank_ms"] is not None]
        out.append({"label": label, "n": len(xs), "rank_p50": _p(xs, 50), "rank_p95": _p(xs, 95)})
    return out


# ------------------------------------------------------------------ 2. request API (middleware)
def _http(window_s: int = 900) -> dict:
    with _lock:
        reqs = list(REQUESTS)
    now = time.time()
    groups: dict[tuple[str, str], list] = {}
    for ts, m, route, st, ms in reqs:
        groups.setdefault((m, route), []).append((ts, st, ms))
    routes = []
    for (m, route), xs in groups.items():
        ms = [x[2] for x in xs]
        routes.append({"method": m, "route": route, "n": len(xs), "p50": _p(ms, 50), "p95": _p(ms, 95),
                       "max": round(max(ms), 1), "errors": sum(1 for x in xs if x[1] >= 500),
                       "last_ms": round(xs[-1][2], 1), "last_at": _iso(xs[-1][0])})
    routes.sort(key=lambda r: (-r["n"], r["route"]))
    recent = [x for x in reqs if now - x[0] <= window_s]
    # số request mỗi phút trong 15 phút gần nhất (cột cũ → mới)
    per_min = [0] * (window_s // 60)
    for ts, *_ in recent:
        i = int((now - ts) // 60)
        if 0 <= i < len(per_min):
            per_min[len(per_min) - 1 - i] += 1
    last5 = [x[4] for x in reqs if now - x[0] <= 300]
    return {"routes": routes, "buffer": len(reqs), "buffer_max": REQUESTS.maxlen,
            "since": _iso(reqs[0][0]) if reqs else None, "per_minute": per_min,
            "last_5min": {"n": len(last5), "p50": _p(last5, 50), "p95": _p(last5, 95),
                          "errors": sum(1 for x in reqs if now - x[0] <= 300 and x[3] >= 500)}}


# ------------------------------------------------------------------ 3. hệ thống
_sys_cache: dict = {"at": 0.0, "data": None}


def _db_info(db: Session) -> dict:
    """Phần đắt (đếm dòng, dung lượng) – lưu đệm 30 s vì trang tự làm mới mỗi 5 s."""
    if _sys_cache["data"] is not None and time.time() - _sys_cache["at"] < 30:
        return _sys_cache["data"]
    q = lambda s: db.execute(text(s)).scalar()
    d = {"version": q("SHOW server_version"),
         "pgvector": q("SELECT extversion FROM pg_extension WHERE extname = 'vector'"),
         "size": q("SELECT pg_size_pretty(pg_database_size(current_database()))"),
         "courses": q("SELECT count(*) FROM courses"), "chunks": q("SELECT count(*) FROM course_chunks"),
         "users": q("SELECT count(*) FROM users"),
         "interactions": q("SELECT count(*) FROM interactions WHERE status = 'completed'")}
    _sys_cache.update(at=time.time(), data=d)
    return d


def _system(db: Session) -> dict:
    from app.services.ai_runtime import runtime as ai_runtime
    from recsys.hybrid.encoder import semantic_encoder
    rt = hybrid_service.hybrid_runtime
    e = rt._engine
    pings = []
    for _ in range(3):
        t = time.perf_counter()
        db.execute(text("SELECT 1"))
        pings.append((time.perf_counter() - t) * 1000)
    eng = None
    if e is not None:
        eng = {"version": e.B.version, "courses": e.n, "lam_max": e.B.lam_max, "mu": e.B.mu, "beta": e.B.beta,
               "loaded_at": _iso(rt.loaded_at) if rt.loaded_at else None, "load_s": rt.load_s}
    try:
        from threadpoolctl import threadpool_info
        blas = max((i["num_threads"] for i in threadpool_info() if i.get("user_api") == "blas"), default=None)
    except Exception:  # noqa: BLE001
        blas = None
    return {"engine": eng, "engine_error": rt.error,
            "encoder": {"ready": semantic_encoder.ready, "model": semantic_encoder.model_name,
                        # hai bộ mã hóa dùng chung MỘT bản BGE-M3 trong RAM: bộ nạp trước mới mất thời gian thật
                        "load_s": max((x for x in (semantic_encoder.load_seconds, ai_runtime.encoder.load_seconds) if x is not None), default=None),
                        "error": semantic_encoder.error},
            "db": {**_db_info(db), "ping_ms": round(statistics.median(pings), 2)},
            "process": {"uptime_s": round(time.time() - STARTED_AT), "python": sys.version.split()[0],
                        "platform": f"{platform.system()} {platform.release()}", "cpu_threads": os.cpu_count(),
                        "blas_threads": blas, "pid": os.getpid()}}


def overview(db: Session, limit: int = 120) -> dict:
    runs = _runs(db, limit)
    return {"generated_at": _iso(time.time()), "summary": _summary(db, runs), "runs": runs,
            "by_history": _by_history(runs), "http": _http(), "system": _system(db)}


# ------------------------------------------------------------------ 4. benchmark theo yêu cầu
def _pick_users(db: Session, targets: tuple[int, ...]) -> dict[int, tuple[int, int]]:
    """Mỗi mục tiêu số khóa đã học → (user_id, số khóa thật) gần nhất, ưu tiên người có hồ sơ."""
    I = M.Interaction
    rows = db.execute(select(I.user_id, func.count()).where(I.status.in_(M.LEARNED_STATUSES))
                      .group_by(I.user_id)).all()
    with_profile = set(db.scalars(select(M.LearnerProfile.user_id).where(
        (M.LearnerProfile.field_cip_code.is_not(None)) | (M.LearnerProfile.career_onet_code.is_not(None)))))
    out = {}
    for tg in targets:
        best = min(rows, key=lambda r: (abs(r[1] - tg), r[0] not in with_profile, r[0]), default=None)
        if best is not None:
            out[tg] = (best[0], int(best[1]))
    return out


def benchmark(db: Session, repeats: int = 5) -> dict:
    t_start = time.perf_counter()
    rt = hybrid_service.hybrid_runtime
    eng = rt.engine(db)
    hidden = hidden_indexes(db)
    picks = _pick_users(db, (1, 5, 10, 30))
    cases: list[tuple[str, str, int | None, HybridContext | None]] = [("empty", "Empty account", None, HybridContext())]
    base10 = picks.get(10)
    if base10:
        cases.append(("profile", "Profile only", base10[0], None))
    for tg in (1, 5, 10, 30):
        if tg in picks:
            cases.append((f"h{tg}", f"{picks[tg][1]} courses learned", picks[tg][0], None))

    rows = []
    for key, label, uid, ctx0 in cases:
        ctx_ms: list[float] = []
        if uid is not None:
            user = db.get(M.User, uid)
            for _ in range(repeats):
                t = time.perf_counter()
                ctx = hybrid_service.build_context(db, user)
                ctx_ms.append((time.perf_counter() - t) * 1000)
            if key == "profile":
                ctx = replace(ctx, history=[], cache_key=f"bench_{key}")
        else:
            ctx = ctx0
        res, Ts, wall = None, [], []
        for i in range(repeats + 1):                  # lần 0 = khởi động (bộ đệm CPU / BLAS), bỏ
            t = time.perf_counter()
            res = eng.recommend(ctx, k=10, mode="hybrid", hidden=hidden)
            w = (time.perf_counter() - t) * 1000
            if i:
                Ts.append(res["timings"]); wall.append(w)
        med = lambda k: round(float(np.median([float(x.get(k, 0)) for x in Ts])), 2)
        steps = {k: med(k) for k in STEPS if k not in ("runtime_ms", "context_ms", "post_ms")}
        steps["context_ms"] = round(float(np.median(ctx_ms)), 2) if ctx_ms else 0.0
        rows.append({"key": key, "label": label, "user_id": uid, "n_history": res["n_history"],
                     "has_profile": res["has_profile"], "n_candidates": res["n_candidates"], "steps": steps,
                     "rank_ms": med("rank_ms"), "engine_ms": med("total_ms"),
                     "rank_p95": round(float(np.percentile([float(x["rank_ms"]) for x in Ts], 95)), 2)})
    return {"rows": rows, "repeats": repeats, "courses": eng.n, "model_version": eng.B.version,
            "took_s": round(time.perf_counter() - t_start, 2), "measured_at": _iso(time.time())}
