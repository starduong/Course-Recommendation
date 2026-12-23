"""Đo tốc độ xử lý của hệ thống (docs/PERFORMANCE.md).

Hai phần:
  inproc – trong tiến trình: nạp BGE-M3 / engine, mã hóa BGE-M3 (độ trễ theo độ dài, thông lượng theo batch), BM25,
           các bước của một lần gợi ý theo nhóm người học, dựng lại Markov, truy vấn pgvector (EXPLAIN ANALYZE).
  http   – đầu cuối qua HTTP: tự khởi động một uvicorn riêng (cổng 8765, 1 worker như run.bat), đo thời gian khởi động,
           độ trễ từng endpoint, kịch bản người dùng mới → hồ sơ → học khóa, tải đồng thời; tài khoản đo
           (bench_*@example.com) bị xóa khi kết thúc (ON DELETE CASCADE) nên dữ liệu trở lại như cũ.

Chạy (từ backend/):  python -m scripts.benchmark_perf [--phase inproc|http|all] [--quick]
Kết quả: logs/benchmark/perf_<thời điểm>.json
Không ghi gì vào bộ đệm vector (artifacts/cache) và không đổi dữ liệu gốc.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "logs" / "benchmark"
PORT = 8765
BENCH_PREFIX = "bench_"


# ====================================================================== tiện ích đo
def stats(xs: list[float]) -> dict:
    """Thống kê độ trễ (ms). Phân vị nội suy tuyến tính; n nhỏ thì p95/p99 gần với max."""
    a = np.asarray(xs, float)
    if not len(a):
        return {"n": 0}
    return {"n": int(len(a)), "mean": round(float(a.mean()), 2), "p50": round(float(np.percentile(a, 50)), 2),
            "p95": round(float(np.percentile(a, 95)), 2), "p99": round(float(np.percentile(a, 99)), 2),
            "min": round(float(a.min()), 2), "max": round(float(a.max()), 2),
            "std": round(float(a.std(ddof=1)) if len(a) > 1 else 0.0, 2)}


def timeit(fn, n: int, warmup: int = 1) -> tuple[list[float], object]:
    out = None
    for _ in range(warmup):
        out = fn()
    xs = []
    for _ in range(n):
        t = time.perf_counter()
        out = fn()
        xs.append((time.perf_counter() - t) * 1000)
    return xs, out


class _PMC(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]


def mem_mb(pid: int | None = None) -> dict:
    """Working set (RAM thực đang dùng) và đỉnh working set của một tiến trình Windows, MB."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wt.HANDLE
    k32.OpenProcess.restype = wt.HANDLE
    k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    k32.CloseHandle.argtypes = [wt.HANDLE]
    k32.K32GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(_PMC), wt.DWORD]
    h = k32.GetCurrentProcess() if pid is None else k32.OpenProcess(0x1000 | 0x0010, False, pid)
    pmc = _PMC()
    pmc.cb = ctypes.sizeof(_PMC)
    ok = k32.K32GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb)
    if pid is not None:
        k32.CloseHandle(h)
    if not ok:
        return {}
    return {"working_set_mb": round(pmc.WorkingSetSize / 2**20, 1), "peak_working_set_mb": round(pmc.PeakWorkingSetSize / 2**20, 1)}


def environment() -> dict:
    import torch
    import sentence_transformers
    import transformers
    import xgboost
    from sqlalchemy import text
    from app.db.session import SessionLocal
    cpu = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "(Get-CimInstance Win32_Processor | Select-Object -First 1 Name,NumberOfCores,NumberOfLogicalProcessors"
                          " | ConvertTo-Json -Compress); [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB,1)"],
                         capture_output=True, text=True).stdout.strip().splitlines()
    with SessionLocal() as db:
        pg = db.execute(text("SELECT version()")).scalar().split(",")[0]
        pgv = db.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")).scalar()
    return {"cpu": json.loads(cpu[0]), "ram_gb": float(cpu[1]), "os": platform.platform(), "python": sys.version.split()[0],
            "torch": torch.__version__, "torch_threads": torch.get_num_threads(), "cuda": torch.cuda.is_available(),
            "sentence_transformers": sentence_transformers.__version__, "transformers": transformers.__version__,
            "xgboost": xgboost.__version__, "postgresql": pg, "pgvector": pgv}


def data_sizes() -> dict:
    from sqlalchemy import text
    from app.db.session import SessionLocal
    q = {
        "courses": "SELECT count(*) FROM courses",
        "course_chunks": "SELECT count(*) FROM course_chunks",
        "course_chunk_embeddings": "SELECT count(*) FROM course_chunk_embeddings",
        "course_chunk_lexical": "SELECT count(*) FROM course_chunk_lexical l JOIN rec_model_versions v ON v.id = l.model_version_id WHERE v.is_active",
        "users": "SELECT count(*) FROM users",
        "learner_profile_chunk_embeddings": "SELECT count(*) FROM learner_profile_chunk_embeddings",
        "interactions_learned": "SELECT count(*) FROM interactions WHERE status = 'completed'",
    }
    tables = ["course_chunk_embeddings", "course_chunk_lexical", "course_chunks", "courses", "interactions",
              "learner_profile_chunk_embeddings", "cip_programs", "onet_occupations", "onet_alt_titles", "users"]
    with SessionLocal() as db:
        out = {k: int(db.execute(text(v)).scalar()) for k, v in q.items()}
        out["table_size_mb"] = {t: round(db.execute(text("SELECT pg_total_relation_size(:t)"), {"t": t}).scalar() / 2**20, 1)
                                for t in tables}
        out["database_size_mb"] = round(db.execute(text("SELECT pg_database_size(current_database())")).scalar() / 2**20, 1)
        out["ann_indexes"] = [r[0] for r in db.execute(text(
            "SELECT indexname FROM pg_indexes WHERE indexdef ILIKE '%hnsw%' OR indexdef ILIKE '%ivfflat%'"))]
    return out


# ====================================================================== phần 1: trong tiến trình
def bench_embedding(quick: bool) -> dict:
    from sqlalchemy import text
    from app.db.session import SessionLocal
    from app.services.ai_runtime import runtime
    from recsys.hybrid import config as C
    from recsys.hybrid.encoder import semantic_encoder as SE
    res: dict = {}
    m0 = mem_mb()
    t = time.perf_counter()
    model = SE.load()
    res["load_s"] = round(time.perf_counter() - t, 2)
    res["mem_before_mb"], res["mem_after_load_mb"] = m0, mem_mb()
    res["params_millions"] = round(sum(p.numel() for p in model.parameters()) / 1e6, 1)

    with SessionLocal() as db:
        rows = db.execute(text("SELECT chunk_key, content FROM course_chunks")).all()
        prof = db.execute(text("SELECT c.chunk_key, c.content FROM learner_profile_chunks c "
                               "JOIN users u ON u.id = c.user_id WHERE u.email = 'learner217905228@dataset.local'")).all()
    tok = model.tokenizer
    t = time.perf_counter()
    lens = [len(x) for x in tok([r[1] for r in rows], add_special_tokens=True, truncation=False)["input_ids"]]
    res["tokenize_all_s"] = round(time.perf_counter() - t, 2)
    by: dict = {}
    for (k, _), n in zip(rows, lens):
        by.setdefault(k, []).append(n)
    res["tokens_per_chunk"] = {k: {"n": len(v), "mean": round(float(np.mean(v)), 1), "p50": int(np.percentile(v, 50)),
                                   "p95": int(np.percentile(v, 95)), "max": int(max(v)),
                                   "truncated_pct": round(100 * float(np.mean(np.asarray(v) > C.SEM_MAX_LEN)), 2)}
                               for k, v in sorted(by.items())}
    res["total_chunks"] = len(rows)
    res["total_tokens_capped"] = int(sum(min(n, C.SEM_MAX_LEN) for n in lens))

    # độ trễ 1 văn bản theo độ dài (văn bản thật gần mức token mục tiêu nhất)
    arr = np.asarray(lens)
    single = []
    for target in [16, 64, 128, 256, 512, 1024, 2048, 4096]:
        j = int(np.argmin(np.abs(arr - target)))
        n = 3 if target >= 1024 else 10
        if quick:
            n = 2
        xs, _ = timeit(lambda: SE._raw([rows[j][1]], 1), n, warmup=1)
        single.append({"target_tokens": target, "tokens": int(arr[j]), "tokens_used": int(min(arr[j], C.SEM_MAX_LEN)),
                       "chunk_key": rows[j][0], **stats(xs)})
    res["single_text_latency_ms"] = single

    # chunk hồ sơ thật (3 chunk của người học demo 1) – đúng việc làm khi lưu hồ sơ
    ptexts = [c for _, c in prof]
    plens = [len(x) for x in tok(ptexts, add_special_tokens=True)["input_ids"]]
    xs, _ = timeit(lambda: SE._raw(ptexts, 8), 3 if quick else 10, warmup=1)
    res["profile_3_chunks"] = {"chunks": [k for k, _ in prof], "tokens": plens, **stats(xs)}
    # bộ đệm sha1: văn bản đã mã hóa thì chỉ tra bảng băm
    SE.cache()
    hit = [r[1] for r in rows[:3]]
    cached = all(__import__("hashlib").sha1(x.encode()).hexdigest() in SE.cache() for x in hit)
    xs, _ = timeit(lambda: SE.encode(hit), 200, warmup=1)
    res["cache_hit_3_texts"] = {"all_cached": cached, **stats(xs)}
    SE._dirty = False                                     # không ghi lại bộ đệm
    # truy vấn taxonomy (bge-m3, cắt 512 token): chữ người học gõ
    xs, _ = timeit(lambda: runtime.encode(["data scientist"]), 5 if quick else 20, warmup=1)
    res["taxonomy_query_short"] = stats(xs)

    # thông lượng theo batch: mẫu ngẫu nhiên phân tầng theo chunk_key (seed 42)
    rnd = random.Random(42)
    S = 24 if quick else 96
    keys = sorted(by)
    sample = []
    idx_by = {k: [i for i, r in enumerate(rows) if r[0] == k] for k in keys}
    tot = len(rows)
    for k in keys:
        sample += rnd.sample(idx_by[k], max(1, round(S * len(idx_by[k]) / tot)))
    texts = [rows[i][1] for i in sample]
    toks = int(sum(min(lens[i], C.SEM_MAX_LEN) for i in sample))
    SE._raw(texts[:4], 4)
    thr = []
    for bs in [1, 4, 16]:
        t = time.perf_counter()
        SE._raw(texts, bs)
        s = time.perf_counter() - t
        thr.append({"batch_size": bs, "texts": len(texts), "tokens": toks, "seconds": round(s, 2),
                    "texts_per_s": round(len(texts) / s, 2), "tokens_per_s": round(toks / s, 1),
                    "ms_per_text": round(1000 * s / len(texts), 1)})
    res["throughput"] = thr
    best = max(thr, key=lambda x: x["texts_per_s"])
    res["full_catalog_estimate_min"] = round(len(rows) / best["texts_per_s"] / 60, 1)
    res["full_catalog_estimate_note"] = (f"ngoại suy: {len(rows):,} chunk / {best['texts_per_s']} chunk/s "
                                         f"(batch {best['batch_size']}, mẫu phân tầng {len(texts)} chunk)")
    res["mem_after_encode_mb"] = mem_mb()
    return res


def bench_engine(quick: bool) -> dict:
    from sqlalchemy import text
    from app.db import models as M
    from app.db.session import SessionLocal
    from app.services import hybrid_service as HS
    from app.services.common import hidden_indexes
    from recsys.hybrid import config as C
    from recsys.hybrid.engine import HybridContext, HybridEngine
    from recsys.hybrid.core import ztk
    res: dict = {}
    m0 = mem_mb()
    with SessionLocal() as db:
        T = {}
        t = time.perf_counter(); B = HS.load_bundle(db); T["load_bundle_s"] = time.perf_counter() - t
        t = time.perf_counter(); cat = HS.catalog(db); T["catalog_s"] = time.perf_counter() - t
        t = time.perf_counter(); pop = HS.popularity(db, B.n_items); T["popularity_s"] = time.perf_counter() - t
        t = time.perf_counter(); mk = HS.markov_model(db, B.n_items); T["markov_s"] = time.perf_counter() - t
        t = time.perf_counter(); eng = HybridEngine(B, cat, pop, mk); T["engine_init_s"] = time.perf_counter() - t
        res["load"] = {k: round(v, 2) for k, v in T.items()}
        res["load"]["total_s"] = round(sum(T.values()), 2)
        res["mem_before_mb"], res["mem_after_mb"] = m0, mem_mb()
        res["model"] = {"version": B.version, "n_items": B.n_items, "vocab": len(B.vocab), "mu": B.mu, "beta": B.beta,
                        "lam_max": B.lam_max, "markov_transitions": mk.n_transitions,
                        "dense_matrix_mb": round(sum(e.nbytes for e in B.E.values()) / 2**20, 1),
                        "sparse_matrix_mb": round(sum(d.data.nbytes + d.indices.nbytes + d.indptr.nbytes
                                                      for d in B.D.values()) / 2**20, 1),
                        "bm25_nnz_per_chunk": {k: {"mean": round(float(np.mean(d.getnnz(axis=1)[B.HAS[k]])), 1),
                                                   "max": int(d.getnnz(axis=1).max())} for k, d in B.D.items()},
                        "bm25_density_pct": round(100 * sum(d.nnz for d in B.D.values())
                                                  / sum(int(h.sum()) for h in B.HAS.values()) / len(B.vocab), 4)}

        # dựng lại Markov + độ phổ biến (xảy ra ở request đầu tiên sau khi có lượt học mới)
        def rebuild():
            HS.interactions_stamp(db)
            return HS.popularity(db, B.n_items), HS.markov_model(db, B.n_items)
        xs, _ = timeit(rebuild, 2 if quick else 5, warmup=0)
        res["markov_rebuild_ms"] = stats(xs)
        xs, _ = timeit(lambda: HS.interactions_stamp(db), 50, warmup=2)
        res["interactions_stamp_ms"] = stats(xs)

        # nhóm người học: số khóa đã học 0 / 1 / 4 / 9 / nhiều nhất; có hồ sơ (3 chunk) trừ nhóm "trống"
        hidden = hidden_indexes(db)
        cnt = db.execute(text(
            "SELECT u.id, count(i.id) n, (SELECT count(*) FROM learner_profile_chunk_embeddings e WHERE e.user_id = u.id) np "
            "FROM users u JOIN interactions i ON i.user_id = u.id AND i.status = 'completed' "
            "WHERE u.is_dataset_user GROUP BY u.id")).all()
        def pick(n, need_profile=True):
            c = sorted((r for r in cnt if r.n == n and (r.np == 3 or not need_profile)), key=lambda r: r.id)
            return c[0].id if c else None
        demo = db.scalar(text("SELECT id FROM users WHERE email = 'learner217905228@dataset.local'"))
        heavy = max(cnt, key=lambda r: (r.n, -r.id))
        tds_key = db.scalar(text("SELECT course_key FROM courses WHERE title = 'Tools for Data Science' ORDER BY id LIMIT 1"))
        groups = [("empty", None, 0), ("profile_only", demo, 0), ("h1_demo_step5", demo, 1), ("h4", pick(4), 4),
                  ("h9_demo1", demo, 9), ("heaviest", heavy.id, heavy.n)]
        N = 5 if quick else 30
        per = []
        for name, uid, nh in groups:
            row = {"group": name, "user_id": uid}
            if uid is None:
                ctx = HybridContext(cache_key="bench")
            else:
                user = db.get(M.User, uid)
                xs, ctx = timeit(lambda: HS.build_context(db, user), N, warmup=1)
                row["build_context_ms"] = stats(xs)
                if name in ("profile_only", "h1_demo_step5"):   # hồ sơ thật của người học demo 1, lịch sử 0 / 1 khóa
                    ctx = HybridContext(history=[(tds_key, "2026-01-01")] if nh == 1 else [],
                                        profile_chunks=ctx.profile_chunks, profile_vecs=ctx.profile_vecs,
                                        interests=ctx.interests, career_goal=ctx.career_goal, field_name=ctx.field_name,
                                        cache_key=f"bench_{name}")
            row["n_history"] = len(ctx.history)
            row["has_profile"] = bool(ctx.profile_vecs)
            # các bước của compute()
            hidx, hw, _ = eng._history(ctx)
            Wd = np.zeros((1, eng.n), np.float32)
            if hidx:
                Wd[0, hidx] = hw
            seen = Wd > 0
            part = {}
            xs, _ = timeit(lambda: eng.markov.score(hidx, hw), N); part["markov_score"] = stats(xs)
            for fam in C.CONTENT:
                xs, (Xf, _) = timeit(lambda: eng._cells(fam, Wd, seen, ctx, hidx, {}), N); part[f"{fam}_54_cells"] = stats(xs)
                xs, raw = timeit(lambda: eng.B.content[fam].predict(Xf), N); part[f"{fam}_xgboost"] = stats(xs)
                xs, _ = timeit(lambda: ztk(raw[None], seen), N); part[f"{fam}_zscore"] = stats(xs)
            row["steps_ms"] = part
            wall, Ts = [], []
            for _ in range(N + 1):
                t = time.perf_counter()
                r = eng.recommend(ctx, k=10, mode="hybrid", hidden=hidden)
                wall.append((time.perf_counter() - t) * 1000)
                Ts.append(r["timings"])
            wall, Ts = wall[1:], Ts[1:]
            row["lambda"], row["n_u"] = r["formula"]["lambda"], r["formula"]["n_u"]
            row["recommend_ms"] = stats(wall)
            row["recommend_timings_p50"] = {k: round(float(np.median([t[k] for t in Ts])), 2) for k in Ts[0]}
            xs, _ = timeit(lambda: [eng.recommend(ctx, k=10, mode=m, hidden=hidden, precomputed=X)
                                    for X in [eng.compute(ctx)] for m in C.MODES], max(3, N // 3))
            row["compare_4_modes_ms"] = stats(xs)
            per.append(row)
        res["per_request"] = per
        # nhiều request cùng lúc trong một tiến trình (như threadpool của FastAPI): OpenBLAS mặc định mỗi phép nhân
        # dùng mọi luồng logic → các request giành CPU của nhau; so với giới hạn OpenBLAS 1 luồng
        from threadpoolctl import threadpool_info, threadpool_limits
        ctx9 = HS.build_context(db, db.get(M.User, demo))
        res["threadpools"] = [{"api": i["internal_api"], "threads": i["num_threads"]} for i in threadpool_info()]

        def run(conc, n):
            def one(_):
                t = time.perf_counter()
                eng.recommend(ctx9, k=10, mode="hybrid", hidden=hidden)
                return (time.perf_counter() - t) * 1000
            t = time.perf_counter()
            with ThreadPoolExecutor(conc) as ex:
                lat = list(ex.map(one, range(n)))
            w = time.perf_counter() - t
            return {"concurrency": conc, "requests": n, "wall_s": round(w, 2), "throughput_rps": round(n / w, 2), **stats(lat)}
        conc = []
        for blas in [None, 1]:
            for c in [1, 2, 4, 8]:
                n = max(8, 2 * c) if quick else max(16, 4 * c)
                if blas is None:
                    r = run(c, n)
                else:
                    with threadpool_limits(blas, user_api="blas"):
                        r = run(c, n)
                conc.append({"blas_threads": blas or "mặc định", **r})
        res["concurrency_inproc"] = conc
        res["mem_end_mb"] = mem_mb()
    return res


def bench_db(quick: bool) -> dict:
    """Độ trễ truy vấn phía PostgreSQL: EXPLAIN (ANALYZE) → Execution Time (không gồm mạng / chuyển kết quả)."""
    from sqlalchemy import text
    from app.db.session import SessionLocal
    N = 3 if quick else 7
    with SessionLocal() as db:
        uid = db.scalar(text("SELECT id FROM users WHERE email = 'learner217905228@dataset.local'"))
        qv = db.execute(text("SELECT vector::text FROM learner_profile_chunk_embeddings WHERE user_id = :u AND chunk_key = 'career'"),
                        {"u": uid}).scalar()
        mv = db.execute(text("SELECT id, vocab_size FROM rec_model_versions WHERE is_active")).one()
        # vector BM25 của chunk 'career' theo đúng cách engine làm (nhị phân, từ điển của phiên bản)
        from app.services import hybrid_service as HS
        from app.db import models as M
        ctx = HS.build_context(db, db.get(M.User, uid))
        B = HS.load_bundle(db)
        qm = B.vectorizer.transform([ctx.profile_chunks["career"]]).tocsr()
        sv = "{" + ",".join(f"{j + 1}:1" for j in sorted(qm.indices)) + "}/" + str(mv.vocab_size)   # pgvector: chỉ số từ 1
        cv = db.execute(text("SELECT vector::text FROM cip_programs WHERE code = '30.7001'")).scalar()
        queries = {
            "dense_knn_title_4114": ("SELECT cc.course_id FROM course_chunk_embeddings e JOIN course_chunks cc ON cc.id = e.chunk_id "
                                     "WHERE cc.chunk_key = 'title' ORDER BY e.vector <=> CAST(:q AS vector) LIMIT 10", {"q": qv}),
            "dense_knn_all_chunks": ("SELECT e.chunk_id FROM course_chunk_embeddings e ORDER BY e.vector <=> CAST(:q AS vector) LIMIT 10",
                                     {"q": qv}),
            "sparse_bm25_description": ("SELECT cc.course_id FROM course_chunk_lexical l JOIN course_chunks cc ON cc.id = l.chunk_id "
                                        "WHERE l.model_version_id = :mv AND cc.chunk_key = 'description' "
                                        "ORDER BY l.weights <#> CAST(:q AS sparsevec) LIMIT 10", {"q": sv, "mv": mv.id}),
            "cip_semantic_2143": ("SELECT code FROM cip_programs WHERE vector IS NOT NULL ORDER BY vector <=> CAST(:q AS vector) LIMIT 10",
                                  {"q": cv}),
            "onet_semantic_1016": ("SELECT code FROM onet_occupations WHERE vector_doc IS NOT NULL "
                                   "ORDER BY vector_doc <=> CAST(:q AS vector) LIMIT 12", {"q": cv}),
            "history_of_user": ("SELECT c.course_key, i.interaction_date FROM interactions i JOIN courses c ON c.id = i.course_id "
                                "WHERE i.user_id = :u AND i.status = 'completed' ORDER BY i.interaction_date, i.id", {"u": uid}),
            "markov_source_rows": ("SELECT i.user_id, c.vector_index, i.interaction_date, i.id FROM interactions i "
                                   "JOIN courses c ON c.id = i.course_id WHERE i.status = 'completed'", {}),
            "course_list_page": ("SELECT id, title FROM courses ORDER BY learners_in_data DESC NULLS LAST, id LIMIT 12", {}),
        }
        out = {}
        for name, (sql, p) in queries.items():
            ex, plan = [], None
            for _ in range(N + 1):
                rows = db.execute(text("EXPLAIN (ANALYZE, FORMAT JSON) " + sql), p).scalar()
                ex.append(rows[0]["Execution Time"])
                plan = rows[0]["Plan"]
            node, scans = plan, []
            stack = [plan]
            while stack:
                n_ = stack.pop()
                if "Scan" in n_["Node Type"]:
                    scans.append(f"{n_['Node Type']} {n_.get('Relation Name', '')}".strip())
                stack += n_.get("Plans", [])
            out[name] = {"execution_ms": stats(ex[1:]), "scans": sorted(set(scans)), "rows": node.get("Actual Rows")}
        out["bm25_query_terms"] = int(qm.nnz)
    return out


# ====================================================================== phần 2: HTTP
def _server_child_pid(launcher: int) -> int:
    """python.exe trong .venv trên Windows là trình khởi chạy → tiến trình máy chủ thật là tiến trình con."""
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"(Get-CimInstance Win32_Process -Filter 'ParentProcessId={launcher}' | "
                        "Where-Object Name -like 'python*' | Select-Object -First 1).ProcessId"],
                       capture_output=True, text=True)
    s = r.stdout.strip()
    return int(s) if s.isdigit() else launcher


def bench_http(quick: bool, blas_threads: int | None = None) -> dict:
    import httpx
    from sqlalchemy import text
    from app.db.session import SessionLocal
    from recsys.hybrid.encoder import SemanticEncoder, sha1
    from recsys.hybrid.core import profile_chunks
    res: dict = {}
    base = f"http://127.0.0.1:{PORT}"
    env = dict(os.environ, PYTHONUTF8="1")
    if blas_threads:
        env["OPENBLAS_NUM_THREADS"] = str(blas_threads)
    res["server_openblas_threads"] = blas_threads or "mặc định"
    log = open(OUT_DIR / f"bench_server_blas{blas_threads or 'default'}.log", "w", encoding="utf-8")
    with SessionLocal() as db:
        baseline = db.execute(text("SELECT count(*), coalesce(max(id), 0) FROM interactions")).one()
    t0 = time.perf_counter()
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT)],
                            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    created: list[str] = []
    try:
        up = eng = enc = None
        with httpx.Client(base_url=base, timeout=300) as c:
            while time.perf_counter() - t0 < 300:
                try:
                    h = c.get("/api/health").json()
                    up = up or time.perf_counter() - t0
                    if h["engine"]["ready"] and eng is None:
                        eng = time.perf_counter() - t0
                    if h["encoder"]["ready"] and h["taxonomy_encoder"]["ready"] and enc is None:
                        enc = time.perf_counter() - t0
                    if eng and enc:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.25)
            res["startup_s"] = {"http_up": round(up, 2), "engine_ready": round(eng, 2), "encoders_ready": round(enc, 2)}
            spid = _server_child_pid(proc.pid)
            res["server_mem_after_startup_mb"] = mem_mb(spid)

            def call(method, url, hdr=None, **kw):
                t = time.perf_counter()
                r = c.request(method, url, headers=hdr, **kw)
                ms = (time.perf_counter() - t) * 1000
                if r.status_code >= 400:
                    raise RuntimeError(f"{method} {url} → {r.status_code}: {r.text[:200]}")
                return ms, float(r.headers.get("X-Response-Time-ms", "nan")), r

            def series(method, url, hdr=None, n=30, warmup=2, **kw):
                for _ in range(warmup):
                    call(method, url, hdr, **kw)
                cl, sv = [], []
                for _ in range(n):
                    a, b, r = call(method, url, hdr, **kw)
                    cl.append(a); sv.append(b)
                return {"client": stats(cl), "server": stats(sv), "bytes": len(r.content)}

            def register():
                email = f"{BENCH_PREFIX}{uuid.uuid4().hex[:10]}@example.com"
                created.append(email)
                ms, sv, r = call("POST", "/api/auth/register", json={"email": email, "password": "Bench12345", "full_name": "Bench"})
                return email, {"Authorization": f"Bearer {r.json()['access_token']}"}, ms
            N = 5 if quick else 30
            ep = {}
            reg = [register() for _ in range(3 if quick else 5)]
            ep["POST /api/auth/register"] = {"client": stats([x[2] for x in reg])}
            email, H, _ = reg[0]
            ep["POST /api/auth/login"] = series("POST", "/api/auth/login", n=max(5, N // 3),
                                                json={"email": email, "password": "Bench12345"})
            ep["GET /api/health"] = series("GET", "/api/health", n=N)
            ep["GET /api/courses (trang 1)"] = series("GET", "/api/courses", H, n=N, params={"page": 1, "page_size": 12})
            ep["GET /api/courses?q=python"] = series("GET", "/api/courses", H, n=N, params={"q": "python"})
            ep["GET /api/courses/facets"] = series("GET", "/api/courses/facets", n=N)
            with SessionLocal() as db:
                tds = db.scalar(text("SELECT id FROM courses WHERE title = 'Tools for Data Science' ORDER BY id LIMIT 1"))
                demo_hist = [r[0] for r in db.execute(text(
                    "SELECT i.course_id FROM interactions i JOIN users u ON u.id = i.user_id "
                    "WHERE u.email = 'learner217905228@dataset.local' AND i.status = 'completed' "
                    "ORDER BY i.interaction_date, i.id"))]
            ep["GET /api/courses/{id}"] = series("GET", f"/api/courses/{tds}", H, n=N)
            ep["GET /api/meta/taxonomy/cip/search?q=data science"] = series(
                "GET", "/api/meta/taxonomy/cip/search", n=max(5, N // 2), params={"q": "data science"})
            ep["GET /api/meta/taxonomy/onet/search?q=data scientist"] = series(
                "GET", "/api/meta/taxonomy/onet/search", n=max(5, N // 2), params={"q": "data scientist"})
            ep["GET /api/me/profile"] = series("GET", "/api/me/profile", H, n=N)
            res["endpoints"] = ep

            # ---- kịch bản người dùng mới (giống docs/DEMO.md Phần 1)
            sc = {}
            sc["recommend_empty"] = series("GET", "/api/recommendations", H, n=N)
            prof = {"field_cip_code": "30.7001", "career_onet_code": "15-2051.00", "interests": ["Machine Learning", "Data Analysis"]}
            ms, sv, _ = call("PUT", "/api/me/profile", H, json=prof)
            sc["put_profile_first"] = {"client_ms": round(ms, 1), "server_ms": sv}
            sc["put_profile_unchanged"] = series("PUT", "/api/me/profile", H, n=max(5, N // 3), warmup=1, json=prof)
            # đổi sang ngành + nghề có văn bản CHƯA nằm trong bộ đệm vector → đo đúng chi phí mã hóa 2 chunk mới
            cache = SemanticEncoder().cache()
            with SessionLocal() as db:
                cips = db.execute(text("SELECT code, definition, title FROM cip_programs WHERE definition IS NOT NULL "
                                       "AND vector IS NOT NULL ORDER BY code")).all()
                onets = db.execute(text("SELECT code, description, title FROM onet_occupations WHERE description IS NOT NULL "
                                        "ORDER BY code")).all()
            rnd = random.Random(7)
            cand_c = [r for r in cips if sha1(profile_chunks(r.definition, r.title, None, None, None)["field"]) not in cache]
            cand_o = [r for r in onets if sha1(profile_chunks(None, None, None, r.description, r.title)["career"]) not in cache]
            rnd.shuffle(cand_c); rnd.shuffle(cand_o)
            chg = []
            for cr, orow in list(zip(cand_c, cand_o))[: (2 if quick else 6)]:
                ms, sv, _ = call("PUT", "/api/me/profile", H, json={"field_cip_code": cr.code, "career_onet_code": orow.code,
                                                                    "interests": prof["interests"]})
                chg.append(ms)
            sc["put_profile_changed_2_new_chunks"] = {"client": stats(chg)}
            call("PUT", "/api/me/profile", H, json=prof)
            sc["recommend_profile_only"] = series("GET", "/api/recommendations", H, n=N)
            ms, sv, _ = call("POST", "/api/me/courses", H, json={"course_id": tds})
            sc["post_complete_course"] = {"client_ms": round(ms, 1), "server_ms": sv}
            ms, sv, r = call("GET", "/api/recommendations", H)
            sc["recommend_first_after_new_interaction"] = {"client_ms": round(ms, 1), "server_ms": sv,
                                                          "engine_total_ms": r.json()["timings"]["total_ms"]}
            sc["recommend_h1"] = series("GET", "/api/recommendations", H, n=N)
            for cid in demo_hist:
                if cid != tds:
                    call("POST", "/api/me/courses", H, json={"course_id": cid})
            ms, sv, r = call("GET", "/api/recommendations", H)
            sc["recommend_first_after_8_new"] = {"client_ms": round(ms, 1), "server_ms": sv}
            sc["n_history_final"] = r.json()["n_history"]
            sc["recommend_h9"] = series("GET", "/api/recommendations", H, n=N)
            sc["compare_h9"] = series("GET", "/api/recommendations/compare", H, n=max(5, N // 3), warmup=1)
            sc["representation_h9"] = series("GET", "/api/me/profile/representation", H, n=max(5, N // 3), warmup=1)
            res["scenario"] = sc

            # ---- tải đồng thời: nhiều người cùng xin gợi ý (mỗi luồng một tài khoản đã có hồ sơ + 9 khóa)
            users = [H]
            for _ in range(7):
                _, h2, _ = register()
                call("PUT", "/api/me/profile", h2, json=prof)
                for cid in demo_hist:
                    call("POST", "/api/me/courses", h2, json={"course_id": cid})
                users.append(h2)
            call("GET", "/api/recommendations", H)            # dựng lại Markov sau các lượt học mới, trước khi đo
            conc = []
            total = 16 if quick else 48
            for level in [1, 2, 4, 8]:
                def one(i):
                    with httpx.Client(base_url=base, timeout=300) as cc:
                        t = time.perf_counter()
                        r = cc.get("/api/recommendations", headers=users[i % len(users)])
                        r.raise_for_status()
                        return (time.perf_counter() - t) * 1000
                t = time.perf_counter()
                with ThreadPoolExecutor(level) as ex:
                    lat = list(ex.map(one, range(total)))
                wall = time.perf_counter() - t
                conc.append({"concurrency": level, "requests": total, "wall_s": round(wall, 2),
                             "throughput_rps": round(total / wall, 2), **stats(lat)})
            res["concurrency_recommend"] = conc
            res["server_mem_end_mb"] = mem_mb(spid)
    finally:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        log.close()
        with SessionLocal() as db:
            n = 0
            if created:
                n = db.execute(text("DELETE FROM users WHERE email = ANY(:e)"), {"e": created}).rowcount
            db.commit()
            after = db.execute(text("SELECT count(*), coalesce(max(id), 0) FROM interactions")).one()
        res["cleanup"] = {"bench_users_deleted": n, "interactions_before": list(baseline), "interactions_after": list(after)}
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["inproc", "http", "all"], default="all")
    ap.add_argument("--quick", action="store_true", help="ít lần lặp – chỉ để thử script")
    ap.add_argument("--blas-threads", type=int, default=None,
                    help="phần http: chạy máy chủ đo với OPENBLAS_NUM_THREADS=N (mặc định: không đặt)")
    a = ap.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = {"started": datetime.now().isoformat(timespec="seconds"), "quick": a.quick, "environment": environment(),
           "data": data_sizes()}
    if a.phase in ("inproc", "all"):
        for name, fn in [("embedding", bench_embedding), ("engine", bench_engine), ("database", bench_db)]:
            t = time.perf_counter()
            out[name] = fn(a.quick)
            print(f"[{name}] xong trong {time.perf_counter() - t:.0f}s", flush=True)
    if a.phase in ("http", "all"):
        t = time.perf_counter()
        out["http"] = bench_http(a.quick, a.blas_threads)
        print(f"[http] xong trong {time.perf_counter() - t:.0f}s", flush=True)
    out["finished"] = datetime.now().isoformat(timespec="seconds")
    tag = f"_blas{a.blas_threads}" if a.blas_threads else ""
    p = OUT_DIR / f"perf_{a.phase}{tag}{'_quick' if a.quick else ''}_{datetime.now():%Y%m%d_%H%M%S}.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(p)


if __name__ == "__main__":
    main()
