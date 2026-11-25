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
    assert "ho_so" in r["active_components"]
    # 3. hoàn thành một khóa → khóa đó biến mất khỏi gợi ý, các thành phần lịch sử được kích hoạt
    cid = r["items"][0]["course"]["id"]
    assert client.post("/api/me/courses", headers=h, json={"course_id": cid, "status": "completed", "rating": 5}).status_code == 201
    r2 = client.get("/api/recommendations?k=10", headers=h).json()
    assert cid not in {it["course"]["id"] for it in r2["items"]}
    assert {"bm25", "bge", "chuyen"} <= set(r2["active_components"]) and r2["n_history"] == 1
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
    assert r["ncf_available"] and set(r["active_components"]) == {"bm25", "bge", "ho_so", "ncf", "chuyen", "pho_bien"}
    assert {"learner_representation", "retrieval", "components", "ranking", "filtered"} <= set(r["insights"])


def test_dataset_history_cannot_be_deleted(client):
    acc = client.get("/api/auth/demo-accounts").json()["accounts"][0]
    t = client.post("/api/auth/demo-login", json={"user_id": acc["user_id"]}).json()["access_token"]
    h = {"Authorization": f"Bearer {t}"}
    cid = client.get("/api/me/courses", headers=h).json()[0]["course"]["id"]
    assert client.delete(f"/api/me/courses/{cid}", headers=h).status_code == 409


def test_presets_and_bad_preset(client):
    h = _register(client)
    assert any(p["default"] for p in client.get("/api/recommendations/presets").json())
    assert client.get("/api/recommendations?preset=khong_co", headers=h).status_code == 400


# ------------------------------------------------------------------ tìm kiếm & khóa học
def test_semantic_search_vietnamese(client):
    r = client.post("/api/search", json={"query": "Tôi muốn học máy học và trí tuệ nhân tạo bằng Python", "k": 5}).json()
    titles = " ".join(x["course"]["title"] for x in r["semantic"]["results"]).lower()
    assert "learning" in titles or "ai" in titles
    sims = [x["similarity"] for x in r["semantic"]["results"]]
    assert sims == sorted(sims, reverse=True)


def test_keyword_search_no_match_is_empty(client):
    r = client.post("/api/search", json={"query": "zzqxv wwkkj", "k": 5, "mode": "keyword"}).json()
    assert r["keyword"]["results"] == []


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
    def fail(_texts):
        raise ServiceUnavailable("Mô hình embedding không tải được", "model_unavailable")
    monkeypatch.setattr(runtime, "encode", fail)
    r = client.post("/api/search", json={"query": "machine learning", "k": 3})
    assert r.status_code == 503 and r.json()["error"]["code"] == "model_unavailable"
    # tìm kiếm từ khóa không cần mô hình nên vẫn hoạt động
    assert client.post("/api/search", json={"query": "machine learning", "k": 3, "mode": "keyword"}).status_code == 200


# ------------------------------------------------------------------ User Profile: Knowledge & Skills, trường đã bỏ
def _skills_of(client, cid: int) -> list[str]:
    from app.db import models as M
    from app.services.profile_service import normalize_skill
    from recsys.engine import split_list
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
    # bộ lọc "ẩn khóa đã học" của tìm kiếm cũng coi khóa này là chưa học
    s = client.post("/api/search", headers=h, json={"query": item["course"]["title"], "k": 50, "mode": "keyword",
                                                     "exclude_learned": True}).json()
    assert cid in {x["course"]["id"] for x in s["keyword"]["results"]}
    # học lại -> trở về lịch sử
    client.post("/api/me/courses", headers=h, json={"course_id": cid, "status": "completed"})
    assert client.get("/api/recommendations?k=5", headers=h).json()["n_history"] == 1


def test_model_names_are_standard_english(client):
    b = client.get("/api/recommendations/benchmark").json()
    assert [(m["name"], m["group"]) for m in b["methods"]] == [
        ("Markov Order-1", "CF"), ("NCF", "CF"), ("BM25", "CBF"), ("TF-IDF", "CBF"), ("BGE", "CBF"), ("SBERT", "CBF"),
        ("MostPop", "Baseline"), ("User Profile (BGE)", "CBF"), ("Random", "Baseline")]
    labels = {c: v["label"] for p in client.get("/api/recommendations/presets").json() for c, v in p["components"].items()}
    assert labels == {"bm25": "BM25", "bge": "BGE", "ho_so": "User Profile (BGE)", "ncf": "NCF",
                      "chuyen": "Markov Order-1", "pho_bien": "MostPop"}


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
def test_pgvector_vectors_and_search_match_numpy(client):
    import numpy as np
    from app.db import vector_store
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        E = runtime.engine(db).art.E
        assert vector_store.max_abs_diff_with_artifact(db, E) == 0.0  # vector trong DB = artifact engine dùng
        rng = np.random.default_rng(0)
        for _ in range(3):
            q = rng.normal(size=E.shape[1]).astype(np.float32)
            q /= np.linalg.norm(q)
            res = vector_store.nearest_courses(db, q, 10, only_active=False)
            expect = np.argsort(-(E @ q), kind="stable")[:10]
            assert [c.vector_index for c, _ in res] == [int(i) for i in expect]
            assert np.allclose([s for _, s in res], (E @ q)[expect], atol=1e-5)
    r = client.post("/api/search", json={"query": "machine learning with python", "k": 5}).json()
    assert r["semantic"]["backend"] == "pgvector" and len(r["semantic"]["results"]) == 5
