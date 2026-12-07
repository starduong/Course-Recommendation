"""Mô hình lai CombSUM · CF + từ vựng + ngữ nghĩa: công thức lõi, engine, giải thích, ràng buộc DB (docs/VECTOR_DB.md)."""
from __future__ import annotations

import numpy as np
import pytest
import scipy.sparse as sp
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import DBAPIError

from recsys.hybrid import config as C
from recsys.hybrid.core import agg, bm25_D, binq, course_chunks, fill, rank_of, zt


# ====================================================================== công thức lõi (không cần DB)
def test_zt_seen_constant_and_clip():
    S = np.array([[1.0, 2.0, 3.0, 100.0], [5.0, 5.0, 5.0, 5.0]], np.float32)
    seen = np.array([[False, False, False, True], [True, False, False, False]])
    z = zt(S, seen)
    assert z[0, 3] == -C.Z_CLIP and abs(z[0, :3].mean()) < 1e-5          # khóa đã học = -10, chuẩn hóa trên khóa chưa học
    assert np.allclose(z[1, 1:], 0) and z[1, 0] == -C.Z_CLIP               # hằng số → z = 0
    assert np.abs(zt(np.array([[0, 0, 0, 1e6]], np.float32), np.zeros((1, 4), bool))).max() <= C.Z_CLIP


def test_agg_tong_max_and_no_history():
    G = np.array([[0, 2, 1], [0, 0, 4], [1, 1, 0]], np.float32)
    W = np.array([[1.0, 0.5, 0], [0, 0, 0]], np.float32)
    assert np.allclose(agg(G, W, "tong")[0], [0, 2, 3])
    assert np.allclose(agg(G, W, "max")[0], [0, 2, 2])
    assert np.all(np.isneginf(agg(G, W, "max")[1]))                        # không lịch sử → -inf → z = 0
    assert np.allclose(zt(agg(G, W, "max")[1:], np.zeros((1, 3), bool)), 0)


def test_fill_uses_mean_of_present_cells():
    G = np.array([[1, 2], [3, 4]], np.float32)
    out = fill(G, np.array([True, False]), np.array([True, True]))
    assert np.allclose(out, [[1, 2], [1.5, 1.5]])


def test_bm25_formula():
    Cm = sp.csr_matrix(np.array([[2, 0, 1], [0, 1, 1]], np.float32))
    D = bm25_D(Cm, 1.2, 0.75).toarray()
    df = np.array([1, 1, 2]); idf = np.log1p((2 - df + 0.5) / (df + 0.5))
    dl = np.array([3, 2]); nrm = 1.2 * (1 - 0.75 + 0.75 * dl / dl.mean())
    assert np.isclose(D[0, 0], idf[0] * 2 * 2.2 / (2 + nrm[0]))
    assert np.allclose((binq(Cm) @ sp.csr_matrix(D).T).toarray()[0, 1], D[1, 2])


def test_course_chunks_keep_values_only():
    ch = course_chunks("ML with Python", "Machine Learning; Python ; ", "Explain ML", "", None, "Intro")
    assert ch == {"title": "ML with Python", "skills": "Machine Learning, Python", "learn": "Explain ML", "prereq": "",
                  "description": "", "syllabus": "Intro"}


def test_rank_mid_for_ties():
    r = rank_of(np.array([[1, 1, 1, 0]], np.float32), np.zeros((1, 4), bool), np.array([0]))
    assert r[0] == 2.0


# ====================================================================== engine + DB (cần phiên bản đang hoạt động)
def _db_ready() -> bool:
    try:
        from app.db.session import engine as E, ping
        if not ping()[0] or "rec_model_versions" not in inspect(E).get_table_names():
            return False
        with E.connect() as c:
            return bool(c.execute(text("SELECT 1 FROM rec_model_versions WHERE is_active")).scalar())
    except Exception:  # noqa: BLE001
        return False


needs_db = pytest.mark.skipif(not _db_ready(), reason="chưa có mô hình lai đang hoạt động (chạy build_hybrid)")


@pytest.fixture(scope="module")
def eng():
    from app.db.session import SessionLocal
    from app.services.hybrid_service import hybrid_runtime
    with SessionLocal() as db:
        return hybrid_runtime.engine(db)


@needs_db
def test_bundle_integrity(eng):
    B = eng.B
    assert len(B.features["lexical"]) == len(B.features["semantic"]) >= 36
    assert {(f["q"], f["d"]) for f in B.features["lexical"] if f["side"] == "course"} == \
        {(a, b) for a in C.COURSE_KEYS for b in C.COURSE_KEYS}
    for k in C.COURSE_KEYS:
        n = np.linalg.norm(B.E[k], axis=1)
        assert np.allclose(n[B.HAS[k]], 1, atol=1e-3) and np.all(n[~B.HAS[k]] == 0)
        assert (B.D[k].getnnz(1) > 0).sum() <= B.HAS[k].sum()
    assert all(f["agg"] in ("tong", "max") for fs in B.features.values() for f in fs if f["side"] == "course")


@needs_db
def test_modes_and_combsum_consistency(eng):
    from recsys.hybrid.engine import HybridContext
    keys = eng.B.course_ids
    ctx = HybridContext(history=[(keys[0], "2024-01-01"), (keys[5], "2024-02-01")], cache_key="pytest")
    X = eng.compute(ctx)
    hyb = eng.mode_score(X["Z"], X["seen"], "hybrid")
    manual = zt(np.sum([X["Z"][c] for c in C.COMPONENTS], 0)[None], X["seen"])[0]
    assert np.allclose(hyb, manual) and X["cf_mode"] == "fold_in"
    for mode in C.MODES:
        res = eng.recommend(ctx, k=5, mode=mode)
        assert len(res["items"]) == 5 and set(res["weights"]) == set(C.MODES[mode]["components"])
        assert not {it["course_id"] for it in res["items"]} & {keys[0], keys[5]}


@needs_db
def test_cold_start_without_profile_falls_back_to_popularity(eng):
    from recsys.hybrid.engine import HybridContext
    res = eng.recommend(HybridContext(), k=5)
    top = [it["idx"] for it in res["items"]]
    assert top == sorted(top, key=lambda i: -eng.pop[i])[:5] and res["cold_start"] and not res["has_profile"]


@needs_db
def test_evidence_is_grounded(eng):
    from recsys.hybrid.engine import HybridContext
    keys = eng.B.course_ids
    ctx = HybridContext(history=[(keys[i], f"2024-0{i + 1}-01") for i in range(3)], cache_key="pytest-ev")
    res = eng.recommend(ctx, k=10, mode="lexical")
    seen_terms = 0
    for it in res["items"]:
        for r in it["reasons"]:
            ev = r["evidence"]
            if ev.get("family") != "lexical" or ev["side"] != "course":
                continue
            j, i = eng.by_id[ev["from_course_key"]].idx, it["idx"]
            q_terms = {eng.B.vocab[t] for t in eng.B.Q[ev["query_chunk"]].getrow(j).indices}
            d_terms = {eng.B.vocab[t] for t in eng.B.D[ev["doc_chunk"]].getrow(i).indices}
            assert set(ev["terms"]) <= q_terms & d_terms and ev["terms"]
            seen_terms += 1
    assert seen_terms > 0
    sem = eng.recommend(ctx, k=10, mode="semantic")
    for it in sem["items"]:
        for r in it["reasons"]:
            ev = r["evidence"]
            if ev.get("side") == "course":
                j = eng.by_id[ev["from_course_key"]].idx
                assert ev["cosine"] == round(float(eng.B.G["semantic"][(ev["query_chunk"], ev["doc_chunk"])][j, it["idx"]]), 3)


@needs_db
def test_dimension_trigger_rejects_wrong_vector():
    from app.db.session import engine as E
    with E.connect() as c:
        tr = c.begin()
        try:
            chunk = c.execute(text("SELECT id FROM course_chunks LIMIT 1")).scalar()
            mid = c.execute(text("SELECT id FROM embedding_models LIMIT 1")).scalar()
            with pytest.raises(DBAPIError, match="chiều"):
                c.execute(text("INSERT INTO course_chunk_embeddings (chunk_id, model_id, vector, content_sha1) "
                               "VALUES (:c, :m, '[1,2,3]', 'x') ON CONFLICT (chunk_id, model_id) DO UPDATE SET vector = EXCLUDED.vector"),
                          {"c": chunk, "m": mid})
        finally:
            tr.rollback()


@needs_db
def test_only_one_active_version():
    from app.db.session import SessionLocal
    from app.db import models as M
    with SessionLocal() as db:
        assert len(db.scalars(select(M.RecModelVersion).where(M.RecModelVersion.is_active)).all()) == 1
