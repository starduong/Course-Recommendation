"""Mô hình lai CombSUM · CF + từ vựng + ngữ nghĩa: công thức lõi, engine, giải thích, ràng buộc DB (docs/VECTOR_DB.md)."""
from __future__ import annotations

import numpy as np
import pytest
import scipy.sparse as sp
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import DBAPIError

from recsys.hybrid import config as C
from recsys.hybrid.core import agg, bm25_D, binq, course_chunks, fill, profile_chunks, rank_of, zt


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


def test_profile_career_chunk_is_onet_description():
    """Chunk nghề đưa vào BM25 / e5 = mô tả nghề O*NET; chỉ khi không có mô tả (nhóm SOC major) mới dùng tên."""
    ch = profile_chunks("Computer Science", "Data Analysis; Python", "Develop and implement analytics…", "Data Scientists")
    assert ch == {"field": "Computer Science", "career": "Develop and implement analytics…", "interests": "Data Analysis; Python"}
    assert profile_chunks(None, None, None, "Computer and Mathematical Occupations")["career"] == \
        "Computer and Mathematical Occupations"
    assert set(profile_chunks(None, None, None, None)) == set(C.PROFILE_KEYS) and "career_desc" not in C.PROFILE_KEYS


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
    res = eng.recommend(HybridContext(), k=5, apply_prereq=False, level_order=False, diversify=False)
    top = [it["idx"] for it in res["items"]]
    assert top == sorted(top, key=lambda i: -eng.pop[i])[:5] and res["cold_start"] and not res["has_profile"]
    # có luật: người mới (chưa có kỹ năng) chỉ nhận khóa không yêu cầu kỹ năng đầu vào, không phải khóa giữa chuỗi
    res = eng.recommend(HybridContext(), k=10)
    lv = [int(eng.level_rank[it["idx"]]) for it in res["items"]]
    assert lv == sorted(lv) and res["rerank"]["user_level"] is None       # người mới: Beginner trước
    for it in res["items"]:
        assert not eng.req[it["idx"]] and it["idx"] not in eng.predecessor


def _check_rules(eng, res, hist: set[int]):
    covered = set().union(*(eng.teach[j] for j in hist)) if hist else set()
    ranks = []
    for it in res["items"]:
        i = it["idx"]
        p = eng.predecessor.get(i)
        if p is not None:
            assert p in hist, "khóa giữa chuỗi khi chưa học khóa liền trước"
        elif eng.req[i]:
            assert 1 - len(eng.req[i] - covered) / len(eng.req[i]) >= C.PREREQ_MIN_COVERAGE - 1e-9
        ranks.append(eng.level_tier(i, eng.user_level(hist)))
        sub = it["substitute_for"]
        if sub is not None:
            j = eng.by_id[sub["course_id"]].idx
            if sub["kind"] == "chain":
                assert eng.cat[j].series == eng.cat[i].series and eng.cat[i].series_order < eng.cat[j].series_order
            else:
                assert eng.teach[i] & (eng.req[j] - covered)
    assert ranks == sorted(ranks), "khóa vượt trình độ hiện tại phải đứng sau"


@needs_db
def test_rerank_rules_hold(eng):
    from recsys.hybrid.engine import HybridContext
    keys = eng.B.course_ids
    for hist in ([0, 5], [0, 1, 2, 3], [eng.n - 1]):
        ctx = HybridContext(history=[(keys[i], f"2024-01-{j + 1:02d}") for j, i in enumerate(hist)], cache_key=f"pytest-r{hist}")
        for mode in ("hybrid", "lexical"):
            res = eng.recommend(ctx, k=10, mode=mode, insights=True)
            assert len(res["items"]) == 10 and res["rerank"]["pool"] == 10 * C.LEVEL_POOL
            _check_rules(eng, res, set(hist))
            sel = {r["idx"] for r in res["insights"]["ranking"] if r["status"] == "selected"}
            assert sel <= {it["idx"] for it in res["items"]}


@needs_db
def test_chain_gate_and_next_step(eng):
    """Khóa thứ 3 của chuỗi bị chặn khi mới học khóa 1 → bước kế tiếp là khóa 2; học khóa 2 rồi thì khóa 3 hợp lệ."""
    lst = next(v for v in eng.series.values() if len(v) >= 3)
    c1, c2, c3 = lst[:3]
    g = eng.gate(c3, {c1}, set(), None, True)
    assert g["kind"] == "chain" and g["predecessor"] == c2 and g["next_step"] == c2
    assert eng.gate(c2, {c1}, set(), None, True) is None          # tiên quyết của khóa trong chuỗi = khóa liền trước
    assert eng.gate(c3, {c1, c2}, set(), None, True) is None
    assert eng.gate(c3, set(), set(), None, True)["next_step"] == c1
    assert eng.gate(c3, set(), set(), None, False) is None          # tắt luật


@needs_db
def test_skill_gate(eng):
    i = next(i for i in range(eng.n) if len(eng.req[i]) >= 2 and i not in eng.predecessor)
    g = eng.gate(i, set(), set(), None, True)
    assert g["kind"] == "skills" and len(g["missing"]) == len(eng.req[i])
    assert eng.gate(i, set(), set(eng.req[i]), None, True) is None
    part = set(list(eng.req[i])[:-1])
    assert eng.gate(i, set(), part, None, True)["missing"]            # thiếu 1 kỹ năng → vẫn chặn (phủ 100%)
    assert eng.gate(i, set(), set(), {i}, True)["kind"] == "hidden"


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
                G = eng.B.pair_rows("semantic", ev["query_chunk"], ev["doc_chunk"], [j])
                assert ev["cosine"] == round(float(G[0, it["idx"]]), 3)


@needs_db
def test_pair_rows_equal_full_filled_matrix(eng):
    """Engine không tính sẵn ma trận n×n: hàng tính theo yêu cầu phải bằng fill(G)[rows] của core."""
    B = eng.B
    rows = [0, 1, B.n_items - 1]
    for fam in ("lexical", "semantic"):
        for a, b in (("title", "skills"), ("learn", "syllabus"), ("prereq", "description")):
            full = B.raw_rows(fam, a, b, np.arange(B.n_items))
            ref = fill(full, B.HAS[a], B.HAS[b])[rows]
            assert np.allclose(B.pair_rows(fam, a, b, rows), ref, atol=1e-5)


@needs_db
def test_items_outside_cf_model_are_neutral(eng):
    """Khóa không có vector BPR/NCF (catalog mở rộng) → z = 0 ở BPR/NCF, vẫn có điểm từ vựng / ngữ nghĩa."""
    from recsys.hybrid.engine import HybridContext
    B = eng.B
    keys = B.course_ids
    X = eng.compute(HybridContext(history=[(keys[0], "2024-01-01")], cache_key="pytest-cold"))
    assert X["Z"]["bpr"].shape == (B.n_items,)
    if B.n_cf < B.n_items:
        assert np.all(X["Z"]["bpr"][B.n_cf:] == 0) and np.all(X["Z"]["ncf"][B.n_cf:] == 0)
        assert np.ptp(X["Z"]["semantic"][B.n_cf:]) > 0
        res = eng.recommend(HybridContext(history=[(keys[B.n_cf], "2024-01-01")], cache_key="pytest-cold2"), k=5)
        assert len(res["items"]) == 5 and res["cf_mode"] == "none"   # chỉ học khóa mới → không fold-in được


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


# ====================================================================== tầng xếp hạng 2 (recsys/hybrid/ranker.py)
@needs_db
def test_ranker_features_match_training(eng):
    """Đặc trưng tĩnh của 178 khóa lúc phục vụ (DB, catalog 4.014) = lúc học (CSV data_Final, catalog 178)."""
    if eng.B.ranker is None:
        pytest.skip("phiên bản không có tầng 2")
    from pathlib import Path
    from scripts.build_ranker import item_side
    n = eng.B.n_cf
    tr = item_side(eng.B.course_ids[:n], Path(__file__).resolve().parents[3] / "data_Final")
    it = eng.item_side
    assert np.allclose(it.pop_prior[:n], tr.pop_prior, atol=1e-5)
    assert np.allclose(it.rating_prior[:n], tr.rating_prior, atol=1e-5)
    assert np.array_equal(it.level[:n], tr.level) and np.array_equal(it.nT[:n], tr.nT) and np.array_equal(it.nR[:n], tr.nR)
    assert np.array_equal(it.pred[:n], tr.pred)


@needs_db
def test_ranker_is_monotone(eng):
    """Ràng buộc đơn điệu: tăng điểm z thành phần / mức đáp ứng tiên quyết không bao giờ làm điểm giảm; bị chặn
    chuỗi / vượt trình độ không bao giờ làm điểm tăng."""
    from recsys.hybrid import ranker as RK
    if eng.B.ranker is None:
        pytest.skip("phiên bản không có tầng 2")
    g = np.random.default_rng(0)
    F = g.normal(size=(1, 500, len(RK.FEATURES))).astype(np.float32)
    base = eng.B.ranker.score(F)
    for f, sign in RK.MONOTONE.items():
        if sign == 0 or f not in eng.B.ranker.features:
            continue
        G = F.copy()
        G[..., RK.FEATURES.index(f)] += 1.0
        d = (eng.B.ranker.score(G) - base) * sign
        assert d.min() >= -1e-6, f


@needs_db
def test_cold_user_uses_stage1(eng):
    """Người chưa có lịch sử nằm ngoài phân phối huấn luyện tầng 2 → dùng CombSUM tầng 1."""
    from recsys.hybrid.engine import HybridContext
    res = eng.recommend(HybridContext(profile_chunks={"interests": "Machine Learning; Data Analysis"}), k=5)
    assert res["ranker"] is None
    if eng.B.ranker is not None:
        keys = eng.B.course_ids
        res = eng.recommend(HybridContext(history=[(keys[0], "2024-01-01")], cache_key="pytest-ltr"), k=5)
        assert res["ranker"] is not None
