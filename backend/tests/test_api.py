"""Integration test: FastAPI ↔ SQL Server ↔ AI engine (dùng database thật đã import).

Chạy: pytest -q  (yêu cầu SQL Server đang chạy, đã chạy init_db + import_data).
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.core.config import get_settings
from app.core.errors import ServiceUnavailable
from app.db.session import get_db, ping
from app.main import app
from app.services.ai_runtime import runtime

pytestmark = pytest.mark.skipif(not ping()[0], reason="SQL Server không sẵn sàng")


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _register(client) -> dict:
    email = f"pytest_{uuid.uuid4().hex[:10]}@example.com"
    r = client.post("/api/auth/register", json={"email": email, "password": "Pytest123", "full_name": "Py Test"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def admin(client):
    s = get_settings()
    r = client.post("/api/auth/login", json={"email": s.admin_email, "password": s.admin_password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ------------------------------------------------------------------ auth & validation
def test_register_validation(client):
    r = client.post("/api/auth/register", json={"email": "bad", "password": "short", "full_name": "x"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    fields = {e["field"] for e in r.json()["error"]["details"]["errors"]}
    assert {"email", "password", "full_name"} <= fields


def test_duplicate_email_and_bad_login(client):
    h = _register(client)
    me = client.get("/api/auth/me", headers=h).json()
    assert client.post("/api/auth/register", json={"email": me["email"], "password": "Pytest123", "full_name": "Dup"}).status_code == 409
    r = client.post("/api/auth/login", json={"email": me["email"], "password": "WrongPass1"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "bad_credentials"


def test_requires_auth_and_bad_token(client):
    assert client.get("/api/recommendations").status_code == 401
    r = client.get("/api/recommendations", headers={"Authorization": "Bearer abc.def.ghi"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_token"


def test_admin_forbidden_for_user(client):
    assert client.get("/api/admin/stats", headers=_register(client)).status_code == 403


# ------------------------------------------------------------------ luồng người dùng mới (cold start → hồ sơ → lịch sử)
def test_new_user_full_flow(client):
    h = _register(client)
    # 1. chưa có hồ sơ, chưa có lịch sử → vẫn có gợi ý (độ phổ biến), không lỗi
    r = client.get("/api/recommendations?k=5", headers=h).json()
    assert r["cold_start"] and not r["has_profile_vector"] and len(r["items"]) == 5
    # 2. hồ sơ thiếu thông tin (chỉ sở thích) → có vector
    p = client.put("/api/me/profile", headers=h, json={"interests": ["Machine Learning"]}).json()
    assert p["has_vector"] and p["profile_text"] == "Interests: Machine Learning." and p["completeness"] < 50
    r = client.get("/api/recommendations?k=5", headers=h).json()
    assert {"lexical", "semantic"} <= set(r["active_components"])   # chỉ có chunk hồ sơ → từ vựng + ngữ nghĩa
    # 3. hoàn thành một khóa → khóa đó biến mất khỏi gợi ý, các thành phần lịch sử được kích hoạt
    cid = r["items"][0]["course"]["id"]
    assert client.post("/api/me/courses", headers=h, json={"course_id": cid, "status": "completed", "rating": 5}).status_code == 201
    r2 = client.get("/api/recommendations?k=10", headers=h).json()
    assert cid not in {it["course"]["id"] for it in r2["items"]}
    assert {"lexical", "semantic"} <= set(r2["active_components"]) and r2["n_history"] == 1
    # catalog 4.014 khóa: khóa id > 178 chưa có lượt học → không có tín hiệu CF (BPR/NCF trung lập, không fold-in được)
    if cid > 178:
        assert r2["cf_mode"] == "none" and not {"bpr", "ncf"} & set(r2["active_components"])
    # học thêm một khóa có lượt học trong dữ liệu (id 1) → CF được kích hoạt
    assert client.post("/api/me/courses", headers=h, json={"course_id": 1, "status": "completed", "rating": 5}).status_code == 201
    r3 = client.get("/api/recommendations?k=10", headers=h).json()
    assert {"itemknn", "bpr", "ncf", "lexical", "semantic"} <= set(r3["active_components"])
    assert r3["cf_mode"] == "fold_in"   # người đăng ký mới: BPR/NCF ước lượng vector từ lịch sử
    # 4. lịch sử tương tác được ghi
    ev = {a["event_type"] for a in client.get("/api/me/activity", headers=h).json()["items"]}
    assert {"register", "profile_update", "recommend", "complete"} <= ev


def test_clearing_profile_removes_vector(client):
    h = _register(client)
    client.put("/api/me/profile", headers=h, json={"field_of_study": "Finance"})
    p = client.put("/api/me/profile", headers=h, json={}).json()
    assert not p["has_vector"] and p["profile_text"] is None


def test_dataset_user_uses_ncf(client):
    acc = client.get("/api/auth/demo-accounts").json()["accounts"][0]
    t = client.post("/api/auth/demo-login", json={"user_id": acc["user_id"]}).json()["access_token"]
    r = client.get("/api/recommendations/insights?k=5", headers={"Authorization": f"Bearer {t}"}).json()
    assert r["ncf_available"] and r["cf_mode"] == "trained" and r["mode"] == "hybrid"
    assert set(r["active_components"]) <= {"itemknn", "bpr", "ncf", "lexical", "semantic"}
    assert {"bpr", "ncf", "itemknn"} <= set(r["active_components"])
    assert {"learner_representation", "retrieval", "components", "fusion", "ranking", "filtered"} <= set(r["insights"])


def test_dataset_history_cannot_be_deleted(client):
    acc = client.get("/api/auth/demo-accounts").json()["accounts"][0]
    t = client.post("/api/auth/demo-login", json={"user_id": acc["user_id"]}).json()["access_token"]
    h = {"Authorization": f"Bearer {t}"}
    cid = client.get("/api/me/courses", headers=h).json()[0]["course"]["id"]
    assert client.delete(f"/api/me/courses/{cid}", headers=h).status_code == 409


def test_presets_and_bad_preset(client):
    h = _register(client)
    modes = client.get("/api/recommendations/presets").json()
    assert [m["key"] for m in modes] == ["hybrid", "cf", "lexical", "semantic"] and modes[0]["default"]
    assert client.get("/api/recommendations?preset=khong_co", headers=h).status_code == 400
    assert client.get("/api/recommendations?mode=khong_co", headers=h).status_code == 422
    assert client.get("/api/recommendations?preset=lai_tat_ca&k=3", headers=h).json()["mode"] == "hybrid"


# ------------------------------------------------------------------ khóa học (Semantic Search đã gỡ)
def test_semantic_search_removed(client):
    assert client.post("/api/search", json={"query": "machine learning", "k": 5}).status_code in (404, 405)
    h = _register(client)
    assert client.get("/api/me/searches", headers=h).status_code == 404
    d = client.get("/api/me/dashboard", headers=h).json()
    assert "recent_searches" not in d and "searches" not in d["stats"]


def test_courses_filters_and_pagination(client):
    r = client.get("/api/courses?level=BEGINNER&page=2&page_size=5").json()
    assert r["page"] == 2 and len(r["items"]) == 5 and all(c["level"] == "BEGINNER" for c in r["items"])
    assert client.get("/api/courses?q=khong-co-khoa-nay-xyz").json()["total"] == 0
    assert client.get("/api/courses/999999").status_code == 404


def test_save_and_unsave(client):
    h = _register(client)
    cid = client.get("/api/courses?page_size=1").json()["items"][0]["id"]
    assert client.put(f"/api/me/saved/{cid}", headers=h).status_code == 204
    assert [s["course"]["id"] for s in client.get("/api/me/saved", headers=h).json()] == [cid]
    assert client.delete(f"/api/me/saved/{cid}", headers=h).status_code == 204
    assert client.get("/api/me/saved", headers=h).json() == []


# ------------------------------------------------------------------ admin
def test_admin_endpoints(client, admin):
    for p in ("/api/admin/stats", "/api/admin/users?kind=web", "/api/admin/courses", "/api/admin/activity", "/api/admin/system"):
        assert client.get(p, headers=admin).status_code == 200, p
    s = client.get("/api/admin/system", headers=admin).json()
    assert s["database"]["ok"] and s["engine"]["ok"]


def test_hidden_course_excluded_everywhere(client, admin):
    h = _register(client)
    top = client.get("/api/recommendations?k=1", headers=h).json()["items"][0]["course"]["id"]
    try:
        client.patch(f"/api/admin/courses/{top}", headers=admin, json={"is_active": False})
        r = client.get("/api/recommendations?k=20", headers=h).json()
        assert top not in {it["course"]["id"] for it in r["items"]}
        assert client.get(f"/api/courses/{top}", headers=h).status_code == 404
    finally:
        client.patch(f"/api/admin/courses/{top}", headers=admin, json={"is_active": True})


# ------------------------------------------------------------------ sự cố hạ tầng
def test_database_down_returns_503(client):
    def broken():
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))
        yield  # pragma: no cover
    app.dependency_overrides[get_db] = broken
    try:
        r = client.get("/api/courses")
        assert r.status_code == 503 and r.json()["error"]["code"] == "database_unavailable"
    finally:
        app.dependency_overrides.clear()


def test_model_unavailable_returns_503(client, monkeypatch):
    """bge-m3 lỗi → gợi ý gần nghĩa của ô chọn ngành vẫn trả ứng viên tra cứu (không 500); tắt hẳn: semantic_used = false."""
    def fail(_texts):
        raise ServiceUnavailable("Mô hình embedding không tải được", "model_unavailable")
    monkeypatch.setattr(runtime, "encode", fail)
    r = client.get("/api/meta/taxonomy/isced/search", params={"q": "MBA"})
    assert r.status_code == 200 and r.json()["items"][0]["code"] == "0413" and not r.json()["semantic_used"]


# ------------------------------------------------------------------ User Profile: Knowledge & Skills, trường đã bỏ
def _skills_of(client, cid: int) -> list[str]:
    from app.db import models as M
    from app.services.profile_service import normalize_skill
    from recsys.text import split_list
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        return [n for n in (normalize_skill(x) for x in split_list(db.get(M.Course, cid).skills_text)) if n]


def test_profile_has_no_removed_fields_and_ignores_them(client):
    h = _register(client)
    p = client.put("/api/me/profile", headers=h, json={"field_of_study": "Finance", "education_level": "Thạc sĩ",
                                                         "learning_goals": "x", "current_skills": [{"name": "Python"}],
                                                         "desired_skills": [{"name": "Deep Learning"}]}).json()
    for k in ("education_level", "learning_goals", "current_knowledge", "current_skills", "desired_skills"):
        assert k not in p
    assert p["knowledge"]["skills"] == [] and p["knowledge"]["n_learned_courses"] == 0
    assert "Skills to Develop" not in p["missing_fields"]
    opts = client.get("/api/meta/profile-options").json()
    assert "education_levels" not in opts and "skills" not in opts
    # Skills to Develop đã bỏ: không còn trong mục gợi ý và dashboard
    it = client.get("/api/recommendations?k=1", headers=h).json()["items"][0]
    assert "desired_skills_matched" not in it
    d = client.get("/api/me/dashboard", headers=h).json()
    assert "desired_skill_coverage" not in d and "desired_skills" not in d["profile"]


def test_knowledge_skills_follow_learned_courses(client):
    h = _register(client)
    ids = [c["id"] for c in client.get("/api/courses?page_size=3").json()["items"][:2]]
    for cid in ids:
        assert client.post("/api/me/courses", headers=h, json={"course_id": cid, "status": "completed"}).status_code == 201
    k = client.get("/api/me/profile", headers=h).json()["knowledge"]
    expected = {s.casefold() for cid in ids for s in _skills_of(client, cid)}
    names = [s["name"] for s in k["skills"]]
    assert {n.casefold() for n in names} == expected and len(names) == len(set(n.casefold() for n in names))
    assert k["source"] == "courses.ky_nang_dat_duoc" and k["n_learned_courses"] == 2
    # đánh dấu "chưa học" một khóa -> kỹ năng chỉ còn từ khóa còn lại, bản ghi vẫn được giữ
    assert client.patch(f"/api/me/courses/{ids[0]}", headers=h, json={"status": "not_learned"}).status_code == 200
    k2 = client.get("/api/me/profile", headers=h).json()["knowledge"]
    assert {s["name"].casefold() for s in k2["skills"]} == {s.casefold() for s in _skills_of(client, ids[1])}
    assert k2["n_learned_courses"] == 1
    assert [m["course"]["id"] for m in client.get("/api/me/courses?status=not_learned", headers=h).json()] == [ids[0]]


def test_not_learned_course_returns_to_candidates(client):
    h = _register(client)
    cid = client.get("/api/recommendations?k=1", headers=h).json()["items"][0]["course"]["id"]
    client.post("/api/me/courses", headers=h, json={"course_id": cid, "status": "completed"})
    r = client.get("/api/recommendations?k=50", headers=h).json()
    assert r["n_history"] == 1 and cid not in {it["course"]["id"] for it in r["items"]}
    client.patch(f"/api/me/courses/{cid}", headers=h, json={"status": "not_learned"})
    r = client.get("/api/recommendations?k=50", headers=h).json()
    assert r["n_history"] == 0 and r["cold_start"]
    item = next(it for it in r["items"] if it["course"]["id"] == cid)
    assert item["course"]["status"] is None  # không còn được xem là đã học
    # học lại -> trở về lịch sử
    client.post("/api/me/courses", headers=h, json={"course_id": cid, "status": "completed"})
    assert client.get("/api/recommendations?k=5", headers=h).json()["n_history"] == 1


def test_model_names_are_standard_english(client):
    b = client.get("/api/recommendations/benchmark").json()
    keys = [m["key"] for m in b["methods"]]
    assert keys[0] in ("hybrid_ltr", "hybrid") and "hybrid" in keys and {"cf", "lexical", "semantic", "itemknn", "bpr", "ncf"} <= set(keys) and "markov" not in keys
    assert all(0 < m["nDCG@10"] < 1 for m in b["methods"]) and b["model_version"]
    labels = {c: v["label"] for p in client.get("/api/recommendations/presets").json() for c, v in p["components"].items()}
    assert labels == {"itemknn": "ItemKNN", "bpr": "BPR-MF", "ncf": "NCF (NeuMF)",
                      "lexical": "BM25 · 36 chunk pairs + profile", "semantic": "e5-base-v2 · 36 chunk pairs + profile"}


def test_manual_test_endpoint(client, admin):
    r = client.get("/api/admin/manual-test", headers=admin)
    assert r.status_code == 200
    d = r.json()
    s = get_settings()
    assert d["enabled"] == s.recommendation_test_enabled
    if d["enabled"]:
        assert [c["case"] for c in d["cases"]] == [n for n, *_ in s.manual_test_cases]
        for c in d["cases"]:
            assert {"user_id", "course_id", "in_top_n", "rank", "treated_as_learned"} <= set(c)
    assert client.get("/api/admin/manual-test", headers=_register(client)).status_code == 403


# ------------------------------------------------------------------ PostgreSQL + pgvector
def test_pgvector_vectors_match_numpy(client):
    import numpy as np
    from app.db import vector_store
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        E = runtime.artifacts().E
        assert vector_store.max_abs_diff_with_artifact(db, E) == 0.0  # vector trong DB = artifact embedding
        rng = np.random.default_rng(0)
        for _ in range(3):
            q = rng.normal(size=E.shape[1]).astype(np.float32)
            q /= np.linalg.norm(q)
            res = vector_store.nearest_courses(db, q, 10, only_active=False)
            expect = np.argsort(-(E @ q), kind="stable")[:10]
            assert [c.vector_index for c, _ in res] == [int(i) for i in expect]
            assert np.allclose([s for _, s in res], (E @ q)[expect], atol=1e-5)
    sim = client.get(f"/api/courses/{res[0][0].id}").json()["similar"]        # "Similar courses" dùng pgvector
    assert len(sim) == 6 and [x["cosine"] for x in sim] == sorted((x["cosine"] for x in sim), reverse=True)


# ------------------------------------------------------------------ bằng chứng của engine (thay tầng giải thích đã gỡ)
def test_every_recommendation_has_engine_evidence(client):
    h = _register(client)
    client.put("/api/me/profile", headers=h, json={"interests": ["Data Analysis"], "career_goal": "Data Scientists"})
    r = client.get("/api/recommendations?k=5", headers=h).json()
    assert "ai_explanations" not in r and r["run_id"]
    for it in r["items"]:
        assert "explanation" not in it and it["reasons"] and all(x["text"] for x in it["reasons"])
    # endpoint giải thích AI đã gỡ
    assert client.get(f"/api/recommendations/{r['run_id']}/ai-explanations", headers=h).status_code == 404
    assert client.get("/api/recommendations/ai-explanations/status", headers=h).status_code in (404, 422)
    assert client.get("/api/advisor/plan", headers=h).status_code == 404
