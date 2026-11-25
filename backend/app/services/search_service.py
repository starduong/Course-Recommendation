"""Semantic Search (BGE-M3 + cosine) và tìm kiếm từ khóa BM25 (đối chứng)."""
from __future__ import annotations

import time

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as M
from app.db import vector_store
from app.schemas import SearchIn
from app.services.ai_runtime import runtime
from app.services.common import card, courses_by_index, log_event, user_course_state
from recsys import config as RC
from recsys.engine import split_list


def _mask(by_idx: dict[int, M.Course], q: SearchIn, status: dict[int, str]) -> np.ndarray:
    n = len(by_idx)
    m = np.ones(n, bool)
    for i, c in by_idx.items():
        if not c.is_active:
            m[i] = False
        elif q.level and c.level != q.level:
            m[i] = False
        elif q.domain and q.domain not in split_list(c.domain) + split_list(c.subdomain):
            m[i] = False
        elif q.exclude_learned and c.id in status:
            m[i] = False
    return m


def search(db: Session, user: M.User | None, q: SearchIn) -> dict:
    eng = runtime.engine(db)
    by_idx = courses_by_index(db)
    saved, status = user_course_state(db, user.id if user else None)
    mask = _mask(by_idx, q, status)
    out: dict = {"query": q.query, "mode": q.mode, "model": RC.EMBED_MODEL}
    t0 = time.perf_counter()
    if q.mode in ("semantic", "compare"):
        t = time.perf_counter()
        qv = runtime.encode([RC.SEARCH_INSTRUCTION + q.query])[0]
        enc_ms = (time.perf_counter() - t) * 1000
        t = time.perf_counter()
        # truy hồi trong PostgreSQL bằng pgvector (cosine <=>), cùng bộ lọc với nhánh BM25
        res = vector_store.nearest_courses(db, qv, q.k, level=q.level, domain=q.domain,
                                           exclude_course_ids=status.keys() if q.exclude_learned else ())
        out["semantic"] = {
            "backend": "pgvector",
            "results": [{"rank": r + 1, "similarity": s, "course": card(c, saved, status)} for r, (c, s) in enumerate(res)],
            "encode_ms": enc_ms, "retrieval_ms": (time.perf_counter() - t) * 1000,
            "vector_dim": int(qv.shape[0]), "vector_preview": [float(x) for x in qv[:16]],
        }
    if q.mode in ("keyword", "compare"):
        t = time.perf_counter()
        res = eng.keyword_search(q.query, q.k, mask)
        out["keyword"] = {
            "results": [{"rank": r + 1, "bm25": s, "course": card(by_idx[i], saved, status)} for r, (i, s) in enumerate(res)],
            "retrieval_ms": (time.perf_counter() - t) * 1000,
        }
    total = (time.perf_counter() - t0) * 1000
    out["latency_ms"] = total
    out["n_candidates"] = int(mask.sum())
    main = out.get("semantic") or out.get("keyword")
    ids = [r["course"]["id"] for r in main["results"]]
    db.add(M.SearchLog(user_id=user.id if user else None, query=q.query, mode=q.mode, top_k=q.k, n_results=len(ids),
                       top_course_ids=",".join(map(str, ids[:10])), latency_ms=total))
    db.commit()
    if user:
        log_event(db, user.id, "search", detail=q.query)
    return out


def recent(db: Session, user_id: int, limit: int = 10) -> list[dict]:
    rows = db.scalars(select(M.SearchLog).where(M.SearchLog.user_id == user_id)
                      .order_by(M.SearchLog.created_at.desc()).limit(limit)).all()
    return [{"id": r.id, "query": r.query, "mode": r.mode, "n_results": r.n_results, "created_at": r.created_at} for r in rows]
