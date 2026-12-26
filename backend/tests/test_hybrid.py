"""Mô hình lai công thức λ · Markov + BGE-M3 + BM25: công thức lõi, Markov, engine, giải thích, ràng buộc DB."""
from __future__ import annotations

import numpy as np
import pytest
import scipy.sparse as sp
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import DBAPIError

from recsys.hybrid import config as C
from recsys.hybrid.core import (agg, bm25_D, binq, course_chunks, fill, formula, lam, profile_chunks, rank_of, trung_tinh,
                                zt, ztk)
from recsys.hybrid.markov import MarkovModel


# ====================================================================== công thức lõi (không cần DB)
def test_zt_seen_constant_and_clip():
    S = np.array([[1.0, 2.0, 3.0, 100.0], [5.0, 5.0, 5.0, 5.0]], np.float32)
    seen = np.array([[False, False, False, True], [True, False, False, False]])
    z = zt(S, seen)
    assert z[0, 3] == -C.Z_CLIP and abs(z[0, :3].mean()) < 1e-5          # khóa đã học = -10, chuẩn hóa trên khóa chưa học
    assert np.allclose(z[1, 1:], 0) and z[1, 0] == -C.Z_CLIP               # hằng số → z = 0
    assert np.abs(zt(np.array([[0, 0, 0, 1e6]], np.float32), np.zeros((1, 4), bool))).max() <= C.Z_CLIP


def test_zt_rounding_noise_on_constant_row_is_zero():
    """Hàng 'hằng số' lệch 1–2 ulp float32 (mọi ứng viên cùng giá trị fill ≈ 11,4) → z = 0, không phải ±1 (lỗi 13/12/2026)."""
    v = np.float32(11.422581)
    S = np.full((1, 278), v, np.float32)
    S[0, ::3] = np.nextafter(v, np.float32(20))                           # nhiễu làm tròn của phép nhân BLAS
    S[0, ::7] = np.nextafter(np.nextafter(v, np.float32(20)), np.float32(20))
    assert np.allclose(zt(S, np.zeros_like(S, bool)), 0)
    S2 = S.copy(); S2[0, 5] = 12.0                                         # khác biệt thật vẫn được giữ
    assert zt(S2, np.zeros_like(S2, bool))[0, 5] > 5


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
    """Chunk ngành / nghề đưa vào BM25 / BGE-M3 = định nghĩa CIP 2020 / mô tả nghề O*NET ("mô tả thay tên" của notebook);
    chỉ khi không có mô tả mới dùng tên. Sở thích 'a; b' → 'a, b' (hàm lst của notebook)."""
    ch = profile_chunks("A program that focuses on…", "Computer Science", "Data Analysis; Python",
                        "Develop and implement analytics…", "Data Scientists")
    assert ch == {"field": "A program that focuses on…", "career": "Develop and implement analytics…",
                  "interests": "Data Analysis, Python"}
    assert profile_chunks(None, "Computer Science", None, None, None)["field"] == "Computer Science"
    assert profile_chunks(None, None, None, None, "Computer and Mathematical Occupations")["career"] == \
        "Computer and Mathematical Occupations"
    assert set(profile_chunks(None, None, None, None, None)) == set(C.PROFILE_KEYS) and "career_desc" not in C.PROFILE_KEYS


def test_course_chunks_keep_values_only():
    ch = course_chunks("ML with Python", "Machine Learning; Python ; ", "Explain ML", "", None, "Intro")
    assert ch == {"title": "ML with Python", "skills": "Machine Learning, Python", "learn": "Explain ML", "prereq": "",
                  "description": "", "syllabus": "Intro"}


def test_ztk_does_not_clip_and_trung_tinh():
    S = np.zeros((1, 200), np.float32); S[0, -1] = 1000.0                   # 1 khóa nổi bật trong 200 → z = √199 ≈ 14,1
    z = ztk(S, np.zeros((1, 200), bool))
    assert z.max() > C.Z_CLIP                                               # điểm dồn vào một khóa: giữ thứ tự, không kẹp
    assert np.allclose(ztk(np.ones((1, 3)), np.zeros((1, 3), bool)), 0)
    T = trung_tinh(np.array([[1, 3, 9]], np.float32), np.array([True, True, False]))
    assert np.allclose(T, [[1, 3, 2]])                                      # khóa thiếu chunk = trung bình của hàng


def test_lambda_formula():
    zm, zs, zl = (np.array([v], np.float32) for v in (2.0, 1.0, -1.0))
    assert np.isclose(lam(0, 50), 0) and np.isclose(lam(50, 50), 0.5)
    assert np.isclose(formula(zm, 0, zs, zl, 50, 0.5)[0], 0.0)              # n = 0 → chỉ nội dung
    assert np.isclose(formula(zm, 50, zs, zl, 50, 0.5)[0], 0.5 * 2 + 0.5 * 0.0)
    assert np.isclose(formula(zm, 150, zs, zl, 50, 1.0)[0], 0.75 * 2 + 0.25 * 1)
    # trần λmax: λ = λmax·n/(n+μ) → không vượt λmax dù n rất lớn; λmax = 1 giữ nguyên dạng gốc
    assert np.isclose(lam(50, 50, 0.4), 0.2) and lam(1e9, 50, 0.4) <= 0.4 and np.isclose(lam(50, 50, 1.0), lam(50, 50))
    assert np.isclose(formula(zm, 150, zs, zl, 50, 1.0, 0.4)[0], 0.3 * 2 + 0.7 * 1)


def test_markov_counts_and_n():
    import pandas as pd
    df = pd.DataFrame({"u": [1, 1, 1, 2, 2], "i": [0, 1, 2, 0, 1],
                       "ngay": ["2024-01-01", "2024-02-01", "2024-03-01", "2024-01-05", "2024-01-06"]})
    mk = MarkovModel.from_history(df, 3)
    assert mk.M[0, 1] == 2 and mk.M[1, 2] == 1 and mk.n_transitions == 3
    assert np.isclose(mk.P[0, 1], 1.0) and np.isclose(mk.P[1, 2], 1.0)
    s, n = mk.score([0, 1], np.array([0.5, 1.0]))
    assert np.allclose(s, [0, 0.5, 1.0]) and np.isclose(n, 0.5 * 2 + 1.0 * 1)
    assert mk.score([], np.zeros(0))[1] == 0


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
def test_formula_and_contributions_consistency(eng):
    from recsys.hybrid.engine import HybridContext
    keys = eng.B.course_ids
    ctx = HybridContext(history=[(keys[0], "2024-01-01"), (keys[5], "2024-02-01")], cache_key="pytest")
    X = eng.compute(ctx)
    hyb = eng.mode_score(X, "hybrid")
    l_ = eng.B.lam_max * X["n_u"] / (X["n_u"] + eng.B.mu)
    manual = l_ * X["Z"]["markov"] + (1 - l_) * (eng.B.beta * X["Z"]["semantic"] + (1 - eng.B.beta) * X["Z"]["lexical"])
    assert np.allclose(hyb, manual, atol=1e-5) and np.isclose(X["lambda"], l_) and X["lambda"] <= eng.B.lam_max + 1e-9
    for mode in C.MODES:
        res = eng.recommend(ctx, k=5, mode=mode)
        assert len(res["items"]) == 5 and set(res["weights"]) == set(C.MODES[mode]["components"])
        assert not {it["course_id"] for it in res["items"]} & {keys[0], keys[5]}
        for it in res["items"]:                     # thanh đóng góp cộng lại đúng bằng điểm
            assert np.isclose(sum(c["contribution"] for c in it["components"].values()), it["score"], atol=1e-4)


@needs_db
def test_z_normalized_to_open_unit_interval_keeps_order(eng):
    """z của Markov / BGE-M3 / BM25 chia cùng một số → |z| lớn nhất = 0,998 (không bao giờ đúng ±1); điểm Hybrid trong
    (-1, 1); thứ tự giống hệt công thức trên z gốc (ztk)."""
    from recsys.hybrid.core import formula as fml, ztk
    from recsys.hybrid.engine import HybridContext
    keys = eng.B.course_ids
    ctx = HybridContext(history=[(keys[0], "2024-01-01"), (keys[5], "2024-02-01")], cache_key="pytest-znorm")
    X = eng.compute(ctx)
    uns = ~X["seen"][0]
    comps = ("markov", "semantic", "lexical")
    top = max(float(np.abs(X["Z"][c][uns]).max()) for c in comps)
    assert np.isclose(top, C.Z_DISPLAY_MAX, atol=1e-5) and top < 1
    hyb = eng.mode_score(X, "hybrid")[uns]
    assert np.all(np.abs(hyb) < 1)
    raw_z = {c: ztk(X["raw"][c][None], X["seen"])[0] for c in comps}
    assert np.allclose(X["Z"]["markov"][uns], raw_z["markov"][uns] * X["z_scale"], atol=1e-5)
    plain = fml(raw_z["markov"], X["n_u"], raw_z["semantic"], raw_z["lexical"], eng.B.mu, eng.B.beta, eng.B.lam_max)[uns]
    assert np.allclose(hyb, plain * X["z_scale"], atol=1e-5)
    assert list(np.argsort(-hyb, kind="stable")[:20]) == list(np.argsort(-plain, kind="stable")[:20])


@needs_db
def test_xgboost_shap_sums_to_prediction(eng):
    from recsys.hybrid.engine import HybridContext
    keys = eng.B.course_ids
    X = eng.compute(HybridContext(history=[(keys[1], "2024-01-01")], cache_key="pytest-shap"), need_ncf=False)
    for fam in C.CONTENT:
        rows = [0, 7, 42]
        sv = eng.B.content[fam].contributions(X["cells"][fam][rows])
        assert sv.shape == (3, len(eng.B.features[fam]) + 1)
        assert np.allclose(sv.sum(1), X["raw"][fam][rows], atol=1e-3)


@needs_db
def test_cold_start_without_profile_falls_back_to_popularity(eng):
    from recsys.hybrid.engine import HybridContext
    res = eng.recommend(HybridContext(), k=5, apply_prereq=False)
    top = [it["idx"] for it in res["items"]]
    assert top == sorted(top, key=lambda i: -eng.pop[i])[:5] and res["cold_start"] and not res["has_profile"]
    # có luật: người mới (chưa có kỹ năng) chỉ nhận khóa không yêu cầu kỹ năng đầu vào, không phải khóa giữa chuỗi;
    # danh sách vẫn xếp đúng theo số lượt học giảm dần và mỗi khóa có câu "Phổ biến" + display_value = số lượt học
    res = eng.recommend(HybridContext(), k=10)
    assert res["popularity_only"]
    pops = [float(eng.pop[it["idx"]]) for it in res["items"]]
    assert pops == sorted(pops, reverse=True)
    # đúng 10 khóa HỢP LỆ phổ biến nhất – không chèn khóa thay thế, không bỏ qua khóa hợp lệ phổ biến hơn
    eligible = [int(i) for i in np.argsort(-eng.pop, kind="stable") if eng.gate(int(i), set(), set(), set(), True) is None]
    assert pops == [float(eng.pop[i]) for i in eligible[:10]]
    for it in res["items"]:
        assert not eng.req[it["idx"]] and it["idx"] not in eng.predecessor
        assert [w["kind"] for w in it["why"]][0] == "popularity"
        assert it["display_value"]["kind"] == "learners"
    shown = [it["display_value"]["value"] for it in res["items"]]
    assert shown == sorted(shown, reverse=True)


def _fake_profile(eng, keys):
    """Hồ sơ giả lập không cần mô hình mã hóa: vector / văn bản = chunk mô tả của một khóa có mô tả."""
    j = int(np.flatnonzero(eng.B.HAS["description"])[3])
    text_ = eng.B.chunk_text["description"][j]
    return ({k: text_ for k in keys}, {k: eng.B.E["description"][j].copy() for k in keys})


@needs_db
@pytest.mark.parametrize("keys", [("field",), ("career",), ("interests",), ("field", "career"),
                                  ("field", "career", "interests")])
def test_why_one_sentence_per_filled_profile_field(eng, keys):
    from recsys.hybrid.engine import HybridContext
    ch, vec = _fake_profile(eng, keys)
    ctx = HybridContext(profile_chunks=ch, profile_vecs=vec, field_name="F", career_goal="C", interests=["I"],
                        cache_key="pytest-why")
    res = eng.recommend(ctx, k=5)
    assert not res["popularity_only"]
    for it in res["items"]:
        kinds = [w["kind"] for w in it["why"]]
        assert sorted(k for k in kinds if k in ("field", "career", "interests")) == sorted(keys)
        assert kinds.count("prereq") == 1 and "popularity" not in kinds and "history" not in kinds
        # câu Xếp hạng đứng đầu, mẫu gọn: "Điểm Hybrid = x; … → xếp #r" (không công thức chi tiết); thành phần trong
        # evidence cộng lại đúng bằng điểm, đúng hạng hiển thị
        sc = it["why"][0]
        assert sc["kind"] == "score" and sc["evidence"]["final_rank"] == it["rank"]
        assert sc["text"].startswith("Điểm Hybrid = ") and f"xếp #{it['rank']}" in sc["text"]
        assert "λ" not in sc["text"] and "z:" not in sc["text"] and "bị loại" not in sc["text"]
        assert np.isclose(sum(sc["evidence"]["contribution"].values()), it["score"], atol=1e-3)
        for w in it["why"]:
            if w["kind"] in keys:
                ev = w["evidence"]
                # câu không chứa số – cosine nằm ở evidence (thanh dưới câu)
                assert not any(c.isdigit() for c in w["text"]) and "cosine" not in w["text"]
                assert 0 < ev["cosine"] <= 1 and 1 <= ev["rank"] <= ev["n"]


@needs_db
@pytest.mark.parametrize("mode", ["hybrid", "markov", "lexical", "semantic"])
def test_why_only_cites_models_of_the_mode(eng, mode):
    """Panel Why chỉ nêu bằng chứng của mô hình tạo ra điểm của chế độ: Markov – lượt học tiếp (không câu hồ sơ /
    nội dung); Lexical – BM25 (không cosine, không Markov); Semantic – BGE-M3 (không từ khóa, không Markov); Hybrid –
    cả ba. Câu Kỹ năng tiên quyết / Chuỗi giữ ở mọi chế độ (luật lọc chung)."""
    from recsys.hybrid.engine import HybridContext
    ch, vec = _fake_profile(eng, ("field", "career", "interests"))
    src = int(np.argmax(eng.markov.t))                        # khóa có nhiều lượt học tiếp nhất → có câu Markov
    ctx = HybridContext(history=[(eng.cat[src].course_id, "2024-01-01")], profile_chunks=ch, profile_vecs=vec,
                        field_name="F", career_goal="C", interests=["I"], cache_key=f"pytest-why-{mode}")
    res = eng.recommend(ctx, k=10, mode=mode)
    seen_markov = False
    for it in res["items"]:
        why = it["why"]
        assert why[0]["kind"] == "score" and sum(w["kind"] == "prereq" for w in why) == 1
        body = [w for w in why[1:] if w["kind"] not in ("prereq", "series")]
        kinds = {w["kind"] for w in body}
        texts = " ".join(w["text"] for w in body)
        markov_line = "lượt học tiếp" in texts
        seen_markov |= markov_line
        if mode == "markov":
            assert kinds <= {"history"} and "cosine" not in texts and "BM25" not in texts and "từ khóa" not in texts
            assert all("lượt học tiếp" in w["text"] for w in body)
        if mode == "lexical":
            assert {"field", "career", "interests"} <= kinds
            assert "cosine" not in texts and not markov_line
            for w in body:
                if w["kind"] in ("field", "career", "interests"):
                    assert "khớp từ khóa" in w["text"] or "không có từ khóa chung" in w["text"]
                    assert "điểm BM25" not in w["text"]
                    if "beat_percent" in w["evidence"]:
                        ev = w["evidence"]
                        assert 1 <= ev["rank"] <= ev["n"] and 0 < ev["bm25"] <= ev["bm25_max"]
        if mode == "semantic":
            assert {"field", "career", "interests"} <= kinds
            assert "BM25" not in texts and "từ khóa" not in texts and "trùng chủ đề" not in texts and not markov_line
            assert all("cosine" in w["evidence"] for w in body)
        if mode == "hybrid":
            assert {"field", "career", "interests", "history"} <= kinds
            assert all("cosine" in w["evidence"] for w in body if w["kind"] in ("field", "career", "interests"))
        assert "…." not in " ".join(w["text"] for w in why)
    assert seen_markov == (mode in ("hybrid", "markov"))


@needs_db
def test_why_history_prereq_and_series(eng):
    from recsys.hybrid.engine import HybridContext
    lst = next(v for v in eng.series.values() if len(v) >= 3)
    hist = lst[:2]
    ctx = HybridContext(history=[(eng.cat[j].course_id, f"2024-0{t + 1}-01") for t, j in enumerate(hist)],
                        cache_key="pytest-why-h")
    X = eng.compute(ctx, need_ncf=False)
    ec = eng._explain_context(ctx, X, "hybrid", [lst[2]])
    why = eng._why(lst[2], X, ec)
    kinds = [w["kind"] for w in why]
    assert "history" in kinds and kinds.count("prereq") == 1
    sr = next(w for w in why if w["kind"] == "series")
    assert sr["ok"] and sr["evidence"]["position"] == 3 and sr["evidence"]["previous_idx"] == lst[1]
    # khóa thứ 3 khi CHƯA học khóa thứ 2 → câu chuỗi báo chưa đủ điều kiện
    ctx1 = HybridContext(history=[(eng.cat[lst[0]].course_id, "2024-01-01")], cache_key="pytest-why-h1")
    X1 = eng.compute(ctx1, need_ncf=False)
    sr1 = next(w for w in eng._why(lst[2], X1, eng._explain_context(ctx1, X1, "hybrid", [lst[2]])) if w["kind"] == "series")
    assert sr1["ok"] is False and "CHƯA" in sr1["text"]
    # câu tiên quyết: đúng số kỹ năng đã / chưa đáp ứng
    i = next(i for i in range(eng.n) if eng.req[i])
    pr = eng._why_prereq(i, {"covered": set()})
    assert pr["ok"] is False and len(pr["evidence"]["missing"]) == len(pr["evidence"]["required"])


def _check_rules(eng, res, hist: set[int]):
    covered = set().union(*(eng.teach[j] for j in hist)) if hist else set()
    ranks = []
    for it in res["items"]:
        i = it["idx"]
        p = eng.predecessor.get(i)
        if p is not None:
            assert p in hist, "khóa giữa chuỗi khi chưa học khóa liền trước"
        if eng.req[i]:                                  # kể cả khóa trong chuỗi đã học khóa trước
            assert 1 - len(eng.req[i] - covered) / len(eng.req[i]) >= C.PREREQ_MIN_COVERAGE - 1e-9
        assert not it["missing_prerequisite_skills"]
        ranks.append(it["position_before_rerank"])
    # luật chỉ LOẠI khóa: thứ tự hiển thị giữ đúng thứ tự điểm → điểm giảm dần theo #1, #2, …
    assert ranks == sorted(ranks)
    sc = [it["score"] for it in res["items"]]
    assert sc == sorted(sc, reverse=True)


@needs_db
def test_rerank_rules_hold(eng):
    from recsys.hybrid.engine import HybridContext
    keys = eng.B.course_ids
    for hist in ([0, 5], [0, 1, 2, 3], [eng.n - 1]):
        ctx = HybridContext(history=[(keys[i], f"2024-01-{j + 1:02d}") for j, i in enumerate(hist)], cache_key=f"pytest-r{hist}")
        for mode in ("hybrid", "lexical"):
            res = eng.recommend(ctx, k=10, mode=mode, trace=True)
            assert len(res["items"]) == 10
            _check_rules(eng, res, set(hist))
            sel = {r["idx"] for r in res["trace"]["ranking"] if r["status"] == "selected"}
            assert sel <= {it["idx"] for it in res["items"]}


@needs_db
def test_chain_gate_and_next_step(eng):
    """Khóa thứ 3 của chuỗi bị chặn khi mới học khóa 1 → bước kế tiếp là khóa 2; học khóa 2 rồi thì khóa 3 hợp lệ."""
    lst = next(v for v in eng.series.values() if len(v) >= 3)
    c1, c2, c3 = lst[:3]
    g = eng.gate(c3, {c1}, set(), None, True)
    assert g["kind"] == "chain" and g["predecessor"] == c2 and g["next_step"] == c2
    full = set(eng.req[c2]) | set(eng.req[c3])                     # đủ kỹ năng → chỉ còn luật chuỗi quyết định
    assert eng.gate(c2, {c1}, full, None, True) is None
    assert eng.gate(c3, {c1, c2}, full, None, True) is None
    if eng.req[c2]:                                                # đã học khóa trước nhưng thiếu kỹ năng → vẫn bị loại
        assert eng.gate(c2, {c1}, set(), None, True)["kind"] == "skills"
    assert eng.gate(c3, set(), set(), None, True)["next_step"] == c1
    assert eng.gate(c3, set(), set(), None, False) is None          # tắt luật


@needs_db
def test_chain_course_still_needs_entry_skills(eng):
    """Đã học khóa liền trước trong chuỗi KHÔNG miễn kiểm tra kỹ năng đầu vào: thiếu kỹ năng vẫn bị loại."""
    from recsys.hybrid.engine import _norm
    i, p = next((i, p) for i, p in eng.predecessor.items() if eng.req[i] - eng.teach[p])
    g = eng.gate(i, {p}, set(eng.teach[p]), None, True)
    assert g is not None and g["kind"] == "skills"
    assert {_norm(x) for x in g["missing"]} == eng.req[i] - eng.teach[p]
    assert eng.gate(i, {p}, set(eng.teach[p]) | eng.req[i], None, True) is None     # đủ kỹ năng → hợp lệ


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
def test_courses_outside_training_set_get_content_scores(eng):
    """Chế độ CF (NCF) đã gỡ (18/12/2026): engine chỉ tính Markov + BM25 + BGE-M3. Khóa ngoài 278 khóa huấn luyện
    XGBoost (catalog mở rộng) vẫn có điểm từ vựng / ngữ nghĩa phân biệt được."""
    from recsys.hybrid.engine import HybridContext
    B = eng.B
    keys = B.course_ids
    X = eng.compute(HybridContext(history=[(keys[0], "2024-01-01")], cache_key="pytest-cold"))
    assert set(X["Z"]) == {"markov", "lexical", "semantic"} and X["cf_mode"] == "skipped" and B.ncf is None
    n_train = 278
    if B.n_items > n_train:
        assert np.ptp(X["Z"]["semantic"][n_train:]) > 0 and np.ptp(X["Z"]["lexical"][n_train:]) > 0
        res = eng.recommend(HybridContext(history=[(keys[n_train], "2024-01-01")], cache_key="pytest-cold2"), k=5)
        assert len(res["items"]) == 5


@needs_db
@pytest.mark.parametrize("col, value, msg", [
    ("embedding", "[1,2,3]", "1024"),                       # cột vector(1024): sai số chiều bị PostgreSQL từ chối
    ("bm25", "{1:1}/5", "vocab_size"),                      # trigger trg_course_chunk_bm25_dim: phải = từ điển hoạt động
])
def test_dimension_checks_reject_wrong_vector(col, value, msg):
    from app.db.session import engine as E
    with E.connect() as c:
        tr = c.begin()
        try:
            chunk = c.execute(text("SELECT id FROM course_chunks LIMIT 1")).scalar()
            with pytest.raises(DBAPIError, match=msg):
                c.execute(text(f"UPDATE course_chunks SET {col} = :v WHERE id = :c"), {"c": chunk, "v": value})
        finally:
            tr.rollback()


@needs_db
def test_only_one_active_version():
    from app.db.session import SessionLocal
    from app.db import models as M
    with SessionLocal() as db:
        assert len(db.scalars(select(M.RecModelVersion).where(M.RecModelVersion.is_active)).all()) == 1


def test_history_same_day_keeps_input_order(eng):
    """Cùng ngày → giữ thứ tự đầu vào (ngày, id lượt học) như build / Markov, không phá hòa theo mã khóa (lỗi 13/12/2026)."""
    from recsys.hybrid.engine import HybridContext
    keys = eng.B.course_ids
    a, b = sorted([keys[3], keys[7]], reverse=True)                     # thứ tự đầu vào ngược với thứ tự mã khóa
    hidx, w, _ = eng._history(HybridContext(history=[(a, "2024-01-01"), (b, "2024-01-01")]))
    assert hidx == [eng.by_id[a].idx, eng.by_id[b].idx] and list(w) == [0.5, 1.0]


@needs_db
@pytest.mark.parametrize("mode", list(C.MODES))
def test_display_value_decreases_with_rank_in_every_mode(eng, mode):
    """Con số hiển thị trên thẻ (điểm của chế độ) giảm dần theo #1, #2, …; câu Xếp hạng nêu điểm và so sánh với khóa
    liền trên, nên khi trình bày có thể nói "khóa #1 có điểm cao nhất"."""
    from recsys.hybrid.engine import HybridContext
    keys = eng.B.course_ids
    ctx = HybridContext(history=[(keys[0], "2024-01-01"), (keys[5], "2024-02-01")], cache_key="pytest-dv")
    res = eng.recommend(ctx, k=10, mode=mode)
    vals = [it["display_value"]["value"] for it in res["items"]]
    assert vals == sorted(vals, reverse=True) and len(vals) == 10
    shown = [it["display_value"]["text"] for it in res["items"]]
    for a, b, x, y in zip(vals, vals[1:], shown, shown[1:]):
        assert a == b or x != y, "hai điểm khác nhau không được hiện thành cùng một số"
    for it in res["items"]:
        sc = it["why"][0]
        assert sc["kind"] == "score" and sc["label"] == "Xếp hạng"
        assert sc["text"].startswith("Điểm") and f"xếp #{it['rank']}" in sc["text"]
        assert it["display_value"]["text"] in sc["text"]
        assert ("cao nhất" in sc["text"]) == (it["rank"] == 1)
        assert f"khóa #{it['rank'] + 1}" not in sc["text"] and "z-score" not in sc["text"]


# ====================================================================== nhiều ngành / nhiều mục tiêu nghề (23/12/2026)
def _two_profiles(eng):
    js = np.flatnonzero(eng.B.HAS["description"])
    a, b = int(js[3]), int(js[len(js) * 2 // 3])      # hai khóa xa nhau, đúng cho mọi cỡ catalog (278 / 4.114)
    return [(eng.B.chunk_text["description"][j], eng.B.E["description"][j].copy()) for j in (a, b)]


@needs_db
@pytest.mark.parametrize("h", ["field", "career"])
def test_multi_choice_profile_cell_is_max_over_choices(eng, h):
    """Ô hồ sơ của nhiều lựa chọn = MAX theo khóa của điểm thô từng lựa chọn (trên các khóa có chunk); một lựa chọn →
    đúng phép tính cũ."""
    from recsys.hybrid.engine import HybridContext
    (ta, va), (tb, vb) = _two_profiles(eng)
    h2 = C.variant_key(h, 2)
    X_a = eng.compute(HybridContext(profile_chunks={h: ta}, profile_vecs={h: va}, cache_key="pytest-mc-a"))
    X_b = eng.compute(HybridContext(profile_chunks={h: tb}, profile_vecs={h: vb}, cache_key="pytest-mc-b"))
    X_ab = eng.compute(HybridContext(profile_chunks={h: ta, h2: tb}, profile_vecs={h: va, h2: vb}, cache_key="pytest-mc-ab"))
    for fam in C.CONTENT:
        for (f, _, ra), (_, _, rb), (_, _, rab) in zip(X_a["rows"][fam], X_b["rows"][fam], X_ab["rows"][fam]):
            if f["side"] != "profile" or f["q"] != h:
                continue
            m = eng.B.HAS[f["d"]]
            assert np.allclose(rab[m], np.maximum(ra, rb)[m], atol=1e-5), (fam, f["d"])
    assert not np.allclose(X_ab["raw"]["semantic"], X_a["raw"]["semantic"])     # lựa chọn thứ 2 có tác dụng


@needs_db
def test_multi_choice_why_names_best_matching_choice(eng):
    from recsys.hybrid.engine import HybridContext
    (ta, va), (tb, vb) = _two_profiles(eng)
    ctx = HybridContext(profile_chunks={"field": ta, "field_2": tb}, profile_vecs={"field": va, "field_2": vb},
                        profile_names={"field": "Ngành A", "field_2": "Ngành B"}, cache_key="pytest-mc-why")
    res = eng.recommend(ctx, k=5)
    seen = set()
    for it in res["items"]:
        w = next(w for w in it["why"] if w["kind"] == "field")
        ev = w["evidence"]
        assert ev["n_choices"] == 2 and ev["profile_variant"] in ("field", "field_2")
        assert ev["name"] == {"field": "Ngành A", "field_2": "Ngành B"}[ev["profile_variant"]]
        assert f"Ngành học “{ev['name']}” (định nghĩa CIP) – khớp nhất trong 2 ngành bạn chọn" in w["text"]
        # lựa chọn được nêu đúng là lựa chọn có cosine cao nhất với khóa (cùng phép MAX của ô hồ sơ)
        i = it["idx"]
        best = {k: max(float(eng.B.E[b][i] @ v) for b in C.COURSE_KEYS if eng.B.HAS[b][i])
                for k, v in (("field", va), ("field_2", vb))}
        assert ev["profile_variant"] == max(best, key=best.get)
        seen.add(ev["profile_variant"])
    assert seen


@needs_db
def test_new_course_bm25_uses_catalog_formula(eng):
    """Khóa do quản trị viên thêm (catalog_admin_service) được đánh BM25 bằng bm25_rows với IDF / độ dài TB của catalog:
    đánh lại chunk của các khóa đã có theo cách đó phải ra ĐÚNG trọng số đã lưu (cùng công thức bm25_D của lúc build)."""
    from sqlalchemy import func, select
    from app.db import models as M
    from app.db.session import SessionLocal
    from recsys.hybrid.core import bm25_rows, idf_from_weights
    B = eng.B
    with SessionLocal() as db:
        avg = dict(db.execute(select(M.CourseChunk.chunk_key, func.avg(M.CourseChunk.bm25_doc_len))
                              .where(M.CourseChunk.bm25_doc_len > 0).group_by(M.CourseChunk.chunk_key)).all())
    n = 0
    for k in C.COURSE_KEYS:
        idf = idf_from_weights(B.D[k])
        for i in range(0, B.n_items, 23):
            if B.chunk_text[k][i]:
                new = bm25_rows(B.vectorizer.transform([B.chunk_text[k][i]]), idf, float(avg[k]), B.k1, B.b)
                assert np.allclose(new.toarray()[0], B.D[k].getrow(i).toarray()[0], rtol=1e-5, atol=1e-6), (k, i)
                n += 1
    assert n > 30


@needs_db
def test_online_state_matches_pandas_rebuild(eng):
    """Tối ưu 25/12/2026: dựng Markov + độ phổ biến từ một truy vấn số nguyên (online_state) phải cho ĐÚNG kết quả như
    cách cũ qua pandas (popularity + markov_model) – từng phần tử."""
    from app.db.session import SessionLocal
    from app.services import hybrid_service as hs
    with SessionLocal() as db:
        p0, m0 = hs.popularity(db, eng.n), hs.markov_model(db, eng.n)
        p1, m1 = hs.online_state(db, eng.n)
    assert np.array_equal(p0, p1) and np.array_equal(m0.t, m1.t)
    assert (m0.M != m1.M).nnz == 0 and (m0.P != m1.P).nnz == 0
    assert ((m0.U.T @ m0.U) != (m1.U.T @ m1.U)).nnz == 0          # số người học chung (giải thích) như cũ


@needs_db
def test_interactions_version_trigger_is_transactional():
    """data_versions.interactions tăng sau mỗi câu lệnh ghi, và phiên khác chỉ thấy khi đã commit."""
    from app.db.session import SessionLocal
    from app.services import hybrid_service as hs
    with SessionLocal() as a, SessionLocal() as b:
        if not a.scalar(text("SELECT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_interactions_version')")):
            pytest.skip("chưa chạy scripts.migrate_perf_tuning")
        s0 = hs.interactions_stamp(b); b.commit()
        a.execute(text("UPDATE interactions SET rating = rating WHERE id = -1"))
        assert hs.interactions_stamp(b) == s0; b.commit()             # chưa commit → phiên khác chưa thấy
        a.rollback()
        assert hs.interactions_stamp(b) == s0; b.commit()             # rollback → không đổi
        a.execute(text("UPDATE interactions SET rating = rating WHERE id = -1")); a.commit()
        s1 = hs.interactions_stamp(b)
        assert s1[0] == "v" and s1[1] == s0[1] + 1
