"""Unit test cho AI engine (không cần database)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from recsys import artifacts as A
from recsys import config as C
from recsys.components import ensemble, profile_text, ranks, recency_weights, zscore
from recsys.engine import CourseMeta, RecommenderEngine, UserContext, split_list

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"
DATA = ROOT.parents[1] / "data_Final"


# ------------------------------------------------------------------ công thức
def test_recency_weights_match_notebook():
    # notebook: 0.5 ** (cumcount(ascending=False) / 1) – khóa gần nhất = 1
    assert np.allclose(recency_weights(4), [0.125, 0.25, 0.5, 1.0])
    assert recency_weights(0).size == 0


def test_zscore_ignores_seen_and_handles_constant():
    x = np.array([[1.0, 2.0, 3.0, 100.0]], np.float32)
    seen = np.array([[False, False, False, True]])
    z = zscore(x, seen)
    assert z[0, 3] == -1e4
    assert np.isclose(z[0, :3].mean(), 0, atol=1e-6) and np.isclose(z[0, :3].std(), 1, atol=1e-5)
    # thành phần không có tín hiệu (hằng số) → z = 0, không gây NaN
    zc = zscore(np.zeros((1, 4), np.float32), seen)
    assert np.all(zc[0, :3] == 0)


def test_zscore_all_seen_no_nan():
    z = zscore(np.ones((1, 3), np.float32), np.ones((1, 3), bool))
    assert np.all(z == -1e4)


def test_ensemble_weighted_sum():
    raw = {"a": np.array([[1, 2, 3]], np.float32), "b": np.array([[3, 2, 1]], np.float32)}
    S, Z = ensemble(raw, np.zeros((1, 3), bool), {"a": 1.0, "b": 0.5})
    assert np.allclose(S, Z["a"] + 0.5 * Z["b"])


def test_ranks_mid_rank_for_ties():
    S = np.array([[0.5, 0.5, 0.1]], np.float32)
    assert ranks(S, np.zeros((1, 3), bool), np.array([0]))[0] == 1.5


def test_profile_text_format():
    assert profile_text("CS", "ML; Data", None) == "Field of study: CS. Interests: ML; Data."
    assert profile_text(None, "  ", None) == ""


def test_ensemble_config_is_notebook_choice():
    w = C.ENSEMBLE.weights
    assert w == {"tfidf": 0.0, "bm25": 0.25, "sbert": 0.0, "bge": 0.25, "ho_so": 0.25, "ncf": 1.0, "chuyen": 1.0, "pho_bien": 0.25}


# ------------------------------------------------------------------ engine trên artifacts thật
@pytest.fixture(scope="module")
def engine():
    if not (ART / "manifest.json").exists():
        pytest.skip("Chưa build artifacts")
    art = A.load(ART)
    k = pd.read_csv(DATA / "khoa_hoc.csv", low_memory=False)
    cat = [CourseMeta(idx=i, course_id=r.courseId, title=r.ten, text=r.van_ban, skills=split_list(r.ky_nang_dat_duoc),
                      required=split_list(r.yeu_cau_dau_vao if isinstance(r.yeu_cau_dau_vao, str) else None),
                      domains=split_list(r.linh_vuc), subdomains=split_list(r.linh_vuc_con),
                      series=r.chuoi if isinstance(r.chuoi, str) else None,
                      series_order=int(r.thu_tu_chuoi) if pd.notna(r.thu_tu_chuoi) else None,
                      prereq_source=r.nguon_tien_quyet, level=r.cap_do, learners=int(r.so_nguoi_hoc_trong_du_lieu))
           for i, r in enumerate(k.itertuples())]
    return RecommenderEngine(art, cat)


def test_artifact_integrity(engine):
    a = engine.art
    assert a.E.shape == (178, C.EMBED_DIM)
    assert np.allclose(np.linalg.norm(a.E, axis=1), 1, atol=1e-3)
    assert np.allclose(a.P_trans.sum(1)[a.P_trans.sum(1) > 0], 1, atol=1e-4)


def test_artifact_tamper_detected(tmp_path):
    if not (ART / "manifest.json").exists():
        pytest.skip()
    for f in ART.iterdir():
        (tmp_path / f.name).write_bytes(f.read_bytes())
    np.save(tmp_path / A.FILES["popularity"], np.zeros(178, np.float32))
    with pytest.raises(A.ArtifactError):
        A.load(tmp_path)


def test_cold_start_user_only_popularity(engine):
    r = engine.recommend(UserContext(), k=5)
    assert r["cold_start"] and r["active_components"] == ["pho_bien"]
    assert len(r["items"]) == 5


def test_seen_courses_excluded(engine):
    hist = [(engine.cat[i].course_id, f"2024-01-0{i + 1}") for i in range(3)]
    r = engine.recommend(UserContext(history=hist), k=20)
    ids = {it["course_id"] for it in r["items"]}
    assert not ids & {h[0] for h in hist}
    assert r["n_candidates"] == 175


def test_prerequisite_chain_filter(engine):
    i, pred = next(iter(engine.predecessor.items()))
    r = engine.recommend(UserContext(), k=178, insights=True)
    assert engine.cat[i].course_id not in {it["course_id"] for it in r["items"]}
    r2 = engine.recommend(UserContext(history=[(engine.cat[pred].course_id, "2024-01-01")]), k=178)
    assert engine.cat[i].course_id in {it["course_id"] for it in r2["items"]}


def test_all_courses_learned_returns_empty(engine):
    hist = [(c.course_id, "2024-01-01") for c in engine.cat]
    r = engine.recommend(UserContext(history=hist), k=10)
    assert r["items"] == [] and r["n_candidates"] == 0


def test_unknown_course_in_history_is_ignored(engine):
    r = engine.recommend(UserContext(history=[("khong-ton-tai", "2024-01-01")]), k=3)
    assert r["n_history"] == 0


def test_explanations_are_consistent(engine):
    hist = [(engine.cat[0].course_id, "2024-01-01")]
    r = engine.recommend(UserContext(history=hist, dataset_user_id=next(iter(engine.art.ncf_users))), k=5)
    for it in r["items"]:
        total = sum(c["contribution"] for c in it["components"].values())
        assert np.isclose(total, it["score"], atol=1e-3)           # giải thích cộng lại đúng bằng điểm
        assert all(x["contribution"] > 0 for x in it["reasons"])     # lý do chỉ từ thành phần đóng góp dương


def test_dataset_user_reproduces_notebook_scoring(engine):
    """Điểm BM25 của 1 người = w @ G_bm25 như theo_G(...,'tong','gan_day_1')."""
    tr = pd.read_csv(DATA / "train.csv").sort_values(["userId", "ngay", "courseId"])
    u = tr.userId.iloc[0]
    h = tr[tr.userId == u]
    raw, *_ = engine.raw_scores(UserContext(history=list(zip(h.courseId, h.ngay))))
    idx = [engine.by_id[c].idx for c in h.courseId]
    w = 0.5 ** np.arange(len(idx) - 1, -1, -1)
    assert np.allclose(raw["bm25"][0], w @ engine.art.G_bm25[idx], atol=1e-3)


def test_parity_report_within_tolerance():
    p = ART / "parity_report.json"
    if not p.exists():
        pytest.skip("Chưa chạy verify_notebook_parity")
    for row in json.loads(p.read_text()):
        assert row["abs_diff_nDCG@10"] <= 0.001, row


def test_display_labels_and_groups():
    assert C.COMPONENT_LABELS == {"bm25": "BM25", "bge": "BGE", "ho_so": "User Profile (BGE)", "ncf": "NCF",
                                  "chuyen": "Markov Order-1", "pho_bien": "MostPop"}
    assert C.COMPONENT_GROUP["pho_bien"] == "Baseline" and C.COMPONENT_GROUP["chuyen"] == "CF"
    # đổi nhãn không được đổi trọng số đã chọn trong notebook
    assert C.ENSEMBLE.active == {"bm25": 0.25, "bge": 0.25, "ho_so": 0.25, "ncf": 1.0, "chuyen": 1.0, "pho_bien": 0.25}


def test_normalize_skill_handles_empty_and_html():
    from app.services.profile_service import normalize_skill
    assert normalize_skill(None) is None and normalize_skill("   ") is None and normalize_skill(" ; ") is None
    assert normalize_skill("  Data&nbsp;Analysis  ") == "Data Analysis"  # &nbsp; -> khoảng trắng thường
    assert normalize_skill("R &amp; Python.") == "R & Python"
    assert normalize_skill("Machine   Learning") == "Machine Learning"


def test_reason_evidence_matches_template_text(engine):
    """`evidence` (dữ kiện cho tầng LLM) phải khớp đúng số liệu trong câu mẫu – không phát sinh số mới."""
    hist = [(engine.cat[0].course_id, "2024-01-01"), (engine.cat[1].course_id, "2024-02-01")]
    r = engine.recommend(UserContext(history=hist, dataset_user_id=next(iter(engine.art.ncf_users))), k=10)
    for it in r["items"]:
        assert set(it["context"]) >= {"next_in_series", "series", "series_order", "n_history"}
        for x in it["reasons"]:
            ev = x["evidence"]
            if x["component"] == "chuyen":
                assert f"{ev['transition_pct']:.1f}%" in x["text"] and ev["from_course"] in x["text"]
            elif x["component"] in ("bge", "bm25"):
                assert ev["similar_to"] in x["text"]
            elif x["component"] == "pho_bien":
                assert f"{ev['learners']:,}" in x["text"]
