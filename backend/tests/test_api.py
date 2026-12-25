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
from app.db import models as M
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
    assert client.get("/api/admin/users", headers=_register(client)).status_code == 403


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
    # chế độ CF (NCF) đã gỡ khỏi ứng dụng (18/12/2026): mode=cf bị từ chối, lai không tính NCF
    assert client.get("/api/recommendations?k=5&mode=cf", headers=h).status_code == 422
    assert r2["cf_mode"] == "skipped" and not r2["ncf_available"]
    # học thêm một khóa có lượt học trong dữ liệu (id 1) → Markov có lượt chuyển → λ > 0
    assert client.post("/api/me/courses", headers=h, json={"course_id": 1, "status": "completed", "rating": 5}).status_code == 201
    r3 = client.get("/api/recommendations?k=10", headers=h).json()
    assert set(r3["active_components"]) == {"markov", "lexical", "semantic"}
    assert r3["formula"]["n_u"] > 0 and 0 < r3["formula"]["lambda"] < 1
    assert abs(sum(r3["weights"].values()) - 1) < 1e-3
    # 4. lịch sử tương tác được ghi
    ev = {a["event_type"] for a in client.get("/api/me/activity", headers=h).json()["items"]}
    assert {"register", "profile_update", "recommend", "complete"} <= ev


def test_clearing_profile_removes_vector(client):
    h = _register(client)
    client.put("/api/me/profile", headers=h, json={"field_of_study": "Finance"})
    p = client.put("/api/me/profile", headers=h, json={}).json()
    assert not p["has_vector"] and p["profile_text"] is None


def test_dataset_user_hybrid_and_compare(client):
    acc = client.get("/api/auth/demo-accounts").json()["accounts"][0]
    t = client.post("/api/auth/demo-login", json={"user_id": acc["user_id"]}).json()["access_token"]
    h = {"Authorization": f"Bearer {t}"}
    r = client.get("/api/recommendations?k=5", headers=h).json()
    assert r["cf_mode"] == "skipped" and r["mode"] == "hybrid"
    assert set(r["active_components"]) <= {"markov", "lexical", "semantic"} and "markov" in r["active_components"]
    assert set(r["weights"]) == {"markov", "lexical", "semantic"} and r["formula"]["lambda"] > 0
    assert client.get("/api/recommendations?k=5&mode=cf", headers=h).status_code == 422   # chế độ CF đã gỡ
    # tab Compare: bảng công thức λ đồng nhất với danh sách Hybrid và câu "Xếp hạng" của panel Why this course
    c = client.get("/api/recommendations/compare?k=5", headers=h).json()
    main = client.get("/api/recommendations?k=5", headers=h).json()
    assert c["formula"] == main["formula"] and c["formula"]["lambda"] > 0
    assert all(set(x["z"]) == {"markov", "lexical", "semantic"} and "id" in x for x in c["ranking"])
    assert [x["position"] for x in c["ranking"]] == list(range(1, len(c["ranking"]) + 1))   # không hụt dòng
    sel = [x for x in c["ranking"] if x["status"] == "selected"]
    assert [x["final_rank"] for x in sel] == [it["rank"] for it in main["items"]]
    assert [x["id"] for x in sel] == [it["course"]["id"] for it in main["items"]]
    assert [x["display"] for x in sel] == [it["display_value"]["text"] for it in main["items"]]
    assert [x["why_score"] for x in sel] == [it["why"][0]["text"] for it in main["items"]]
    assert c["ranking"][-1]["status"] == "selected" and all(x["status"] != "below_cutoff" for x in c["ranking"])
    assert client.get("/api/recommendations/insights?k=5", headers=h).status_code == 404


def test_dataset_history_cannot_be_deleted(client):
    acc = client.get("/api/auth/demo-accounts").json()["accounts"][0]
    t = client.post("/api/auth/demo-login", json={"user_id": acc["user_id"]}).json()["access_token"]
    h = {"Authorization": f"Bearer {t}"}
    cid = client.get("/api/me/courses", headers=h).json()[0]["course"]["id"]
    # trang chi tiết biết nguồn bản ghi → giao diện ẩn "Remove from history" với lịch sử gốc
    assert client.get(f"/api/courses/{cid}", headers=h).json()["history_source"] == "dataset"
    assert client.delete(f"/api/me/courses/{cid}", headers=h).status_code == 409


def test_course_cards_show_live_learner_counts(client):
    """Thẻ khóa học mang learners_count = số lượt "đã học" hiện có; sắp xếp "Popular" giảm dần đúng theo số này."""
    from sqlalchemy import func, select
    from app.db import models as M
    from app.db.session import SessionLocal
    items = client.get("/api/courses", params={"sort": "popular", "page_size": 12}).json()["items"]
    counts = [it["learners_count"] for it in items]
    assert all(isinstance(n, int) for n in counts) and counts == sorted(counts, reverse=True)
    with SessionLocal() as db:
        real = db.scalar(select(func.count()).select_from(M.Interaction).where(
            M.Interaction.course_id == items[0]["id"], M.Interaction.status.in_(M.LEARNED_STATUSES)))
    assert counts[0] == real
    d = client.get(f"/api/courses/{items[0]['id']}").json()
    assert d["learners_count"] == real and all(isinstance(x["learners_count"], int) for x in d["series_courses"])


def test_web_history_source_and_delete(client):
    h = _register(client)
    d0 = client.get("/api/courses/1", headers=h).json()
    assert d0["history_source"] is None      # chưa có bản ghi
    assert client.post("/api/me/courses", headers=h, json={"course_id": 1}).status_code == 201
    d1 = client.get("/api/courses/1", headers=h).json()
    assert d1["history_source"] == "web"
    # số người học hiện có trong dữ liệu: đếm trực tiếp lượt Completed → tăng 1 khi học, trở lại như cũ khi xóa
    assert d1["learners_count"] == d0["learners_count"] + 1
    assert client.delete("/api/me/courses/1", headers=h).status_code == 204
    d2 = client.get("/api/courses/1", headers=h).json()
    assert d2["history_source"] is None and d2["learners_count"] == d0["learners_count"]


def test_presets_and_bad_preset(client):
    h = _register(client)
    modes = client.get("/api/recommendations/presets").json()
    assert [m["key"] for m in modes] == ["hybrid", "markov", "lexical", "semantic"] and modes[0]["default"]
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
    for p in ("/api/admin/users?kind=web", "/api/admin/courses", "/api/admin/activity"):
        assert client.get(p, headers=admin).status_code == 200, p
    # Tab Overview / System đã gỡ: các endpoint cũ không còn
    for p in ("/api/admin/stats", "/api/admin/system", "/api/admin/manual-test"):
        assert client.get(p, headers=admin).status_code == 404, p
    assert client.post("/api/admin/system/reload-engine", headers=admin).status_code in (404, 405)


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


def test_admin_performance_timings(client, admin):
    """Mỗi lần gợi ý lưu thời gian từng bước; rank_ms (cột ms ở Activity) = engine trừ phần tạo câu Why."""
    h = _register(client)
    client.put("/api/me/profile", headers=h, json={"interests": ["Data Analysis"]})
    assert client.get("/api/recommendations?k=5", headers=h).status_code == 200
    assert client.get("/api/admin/performance", headers=h).status_code == 403
    p = client.get("/api/admin/performance", headers=admin).json()
    run = p["runs"][-1]
    s = run["steps"]
    assert s["explain_ms"] > 0 and run["rank_ms"] > 0
    parts = s["markov_ms"] + s["lexical_cells_ms"] + s["lexical_xgb_ms"] + s["semantic_cells_ms"] + s["semantic_xgb_ms"] \
        + s["zscore_ms"] + s["fusion_ms"] + s["rerank_ms"]
    assert parts <= run["rank_ms"] + 1.0                          # các bước con nằm trong thời gian xếp hạng
    assert p["summary"]["window"] >= 1 and p["summary"]["rank_p50"] is not None
    assert p["system"]["engine"]["courses"] > 0 and p["system"]["db"]["ping_ms"] >= 0
    assert any(r["route"] == "/api/recommendations" for r in p["http"]["routes"])
    assert not any(r["route"].startswith("/api/admin/performance") for r in p["http"]["routes"])
    act = client.get("/api/admin/activity", headers=admin).json()["items"][0]
    assert act["rank_ms"] is not None and act["rank_ms"] < act["latency_ms"]
    b = client.post("/api/admin/performance/benchmark?repeats=1", headers=admin).json()
    assert [r["key"] for r in b["rows"]][:2] == ["empty", "profile"]
    for r in b["rows"]:
        assert r["rank_ms"] > 0 and r["engine_ms"] >= r["rank_ms"] and r["steps"]["explain_ms"] > 0


def test_admin_creates_user(client, admin):
    email = f"pytest_{uuid.uuid4().hex[:10]}@example.com"
    body = {"email": email, "password": "Pytest123", "full_name": "  Py   Admin Made ", "role": "user"}
    assert client.post("/api/admin/users", headers=_register(client), json=body).status_code == 403
    r = client.post("/api/admin/users", headers=admin, json=body)
    assert r.status_code == 201, r.text
    u = r.json()
    assert u["email"] == email and u["full_name"] == "Py Admin Made" and u["role"] == "user" and u["is_active"]
    assert client.post("/api/admin/users", headers=admin, json=body).status_code == 409
    bad = client.post("/api/admin/users", headers=admin, json={**body, "email": f"pytest_{uuid.uuid4().hex[:8]}@example.com",
                                                                "password": "short", "role": "root"})
    assert bad.status_code == 422 and {e["field"] for e in bad.json()["error"]["details"]["errors"]} >= {"password", "role"}
    tok = client.post("/api/auth/login", json={"email": email, "password": "Pytest123"})
    assert tok.status_code == 200
    assert client.get("/api/me/profile", headers={"Authorization": f"Bearer {tok.json()['access_token']}"}).status_code == 200


def test_admin_creates_course_indexed_for_recommendations(client, admin):
    """Khóa mới: lưu đủ 6 chunk + vector BGE-M3 + BM25 của phiên bản đang hoạt động, engine nạp lại có khóa mới (có điểm
    nội dung, gợi ý / đánh dấu đã học được), mô hình không đổi phiên bản. Xóa khóa test khi xong (conftest)."""
    from tests.conftest import TEST_COURSE_PREFIX, cleanup_test_courses
    from sqlalchemy import select
    from app.db.session import SessionLocal
    from app.services.hybrid_service import hybrid_runtime
    from recsys.hybrid import config as C
    from recsys.hybrid.engine import HybridContext
    with SessionLocal() as db:
        eng = hybrid_runtime.engine(db)
        n0, ver0 = eng.n, eng.B.version
        py_key = db.scalar(select(M.Course.course_key).where(M.Course.title == "Python for Data Science, AI & Development"))
    title = f"{TEST_COURSE_PREFIX}Applied Geospatial Data Science with Python"
    body = {"title": title, "level": "INTERMEDIATE", "domains": ["Data Science"], "subdomains": ["Data Analysis"],
            "description": "Analyze spatial data with Python: geopandas, maps, coordinate systems and spatial joins for "
                           "real data science projects.",
            "learning_objectives": "Load and clean geospatial datasets; build interactive maps; run spatial statistics",
            "content": "Module 1 Python for spatial data. Module 2 Mapping with folium. Module 3 Spatial joins and analysis.",
            "skills": ["pytest_skill_geo", "Python Programming", "Data Analysis", "python programming"],
            "required_skills": ["Python Programming"], "partner": "Pytest University", "duration_hours": 12}
    assert client.post("/api/admin/courses", headers=admin, json={**body, "series": "X"}).status_code == 422
    try:
        r = client.post("/api/admin/courses", headers=admin, json=body)
        assert r.status_code == 201, r.text
        c = r.json()
        assert c["vector_index"] == n0 and c["index"]["model_version"] == ver0
        assert set(c["index"]["chunks"]) == set(C.COURSE_KEYS) and c["index"]["bm25_terms"]["description"] > 0
        assert c["skills"] == ["pytest_skill_geo", "Python Programming", "Data Analysis"]      # trùng hoa thường → 1
        assert client.post("/api/admin/courses", headers=admin, json=body).status_code == 409
        d = client.get(f"/api/courses/{c['id']}", headers=admin).json()
        assert d["required_skills"] == ["Python Programming"] and d["prerequisite_source"] == "text"
        with SessionLocal() as db:
            eng = hybrid_runtime.engine(db)
            assert eng.n == n0 + 1 and eng.B.version == ver0 and eng.B.course_ids[n0] == c["course_key"]
            assert all(eng.B.HAS[k][n0] for k in C.COURSE_KEYS)
            X = eng.compute(HybridContext(history=[(py_key, "2024-01-01")], cache_key="pytest-newcourse"))
            assert X["Z"]["semantic"][n0] > 0 and X["Z"]["lexical"][n0] > 0      # gần khóa Python for DS hơn TB
        h = _register(client)
        assert client.post("/api/me/courses", headers=h, json={"course_id": c["id"], "status": "completed"}).status_code == 201
        assert client.get("/api/recommendations?k=5", headers=h).status_code == 200
    finally:
        assert cleanup_test_courses() >= 1
    with SessionLocal() as db:
        assert hybrid_runtime.engine(db).n == n0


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
    r = client.get("/api/meta/taxonomy/cip/search", params={"q": "MBA"})
    assert r.status_code == 200 and r.json()["items"][0]["code"] == "52.0201" and not r.json()["semantic_used"]


# ------------------------------------------------------------------ User Profile: Knowledge & Skills, trường đã bỏ
def _skills_of(client, cid: int) -> list[str]:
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


def test_why_panel_fields_link_sources_and_rerank(client):
    """Why this course: tóm tắt thành phần chính, chi tiết re-rank, khóa nguồn trong bằng chứng có id DB đúng."""
    h = _register(client)
    client.put("/api/me/profile", headers=h, json={"interests": ["Data Analysis"], "career_goal": "Data Scientists"})
    ids = [c["id"] for c in client.get("/api/courses?page_size=3").json()["items"][:2]]
    for cid in ids:
        assert client.post("/api/me/courses", headers=h, json={"course_id": cid, "status": "completed"}).status_code == 201
    r = client.get("/api/recommendations?k=5", headers=h).json()
    srcs = 0
    for it in r["items"]:
        s = it["summary"]
        assert s["driver"] is None or s["driver"] in it["components"]
        assert abs(sum(s["shares"].values()) - 1) < 1e-3 or s["driver"] is None
        rd = it["rerank_detail"]
        assert rd["score_rank"] == it["position_before_rerank"] and isinstance(rd["held_back"], dict)
        assert it["n_candidates"] >= len(r["items"])
        assert it["career_alignment"] is None or it["career_alignment"]["level"] in ("High", "Medium", "Low")
        for x in it["reasons"]:
            ev = x.get("evidence") or {}
            assert "from_idx" not in ev
            if ev.get("from_course_key"):
                srcs += 1
                assert ev["from_id"] in ids   # khóa nguồn là khóa người học đã học
    assert srcs > 0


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
    modes = client.get("/api/recommendations/presets").json()
    assert [m["key"] for m in modes] == ["hybrid", "markov", "lexical", "semantic"] and modes[0]["default"]
    assert all(0 < m["test_ndcg10"] < 1 for m in modes) and modes[0]["model_version"]
    assert client.get("/api/recommendations/benchmark").status_code == 404     # chỉ trang Pipeline Insights dùng, đã gỡ
    labels = {c: v["label"] for p in client.get("/api/recommendations/presets").json() for c, v in p["components"].items()}
    assert labels == {"markov": "Markov (order-1)",
                      "lexical": "BM25 · 54 cells · XGBoost", "semantic": "BGE-M3 · 54 cells · XGBoost"}


def test_schema_is_lean_and_constrained(client):
    """Lược đồ gọn (17/12/2026 bỏ bảng / cột / chỉ mục thừa; 25/12/2026 gộp 27 → 19 bảng – scripts/migrate_schema_compact):
    bảng / cột trong DB trùng models.py, chỉ một phiên bản mô hình, ràng buộc CHECK cho các cột liệt kê, nhật ký gợi ý
    dạng JSONB, vector BGE-M3 cố định 1.024 chiều."""
    from sqlalchemy import inspect, text
    from app.db.session import Base, engine
    insp = inspect(engine)
    assert set(insp.get_table_names()) == set(Base.metadata.tables)
    assert len(insp.get_table_names()) == 19
    assert not {"profile_skills", "model_registry", "course_embeddings", "embedding_models", "lexical_terms",
                "fusion_weights", "course_chunk_embeddings", "course_chunk_lexical", "learner_profile_chunk_embeddings",
                "skills", "course_skills", "course_categories"} & set(insp.get_table_names())
    for t in Base.metadata.sorted_tables:                      # cột trong DB = cột trong models.py
        assert {c["name"] for c in insp.get_columns(t.name)} == set(t.columns.keys()), t.name
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM rec_model_versions")).scalar() == 1
        assert c.execute(text("SELECT count(*) FROM pg_indexes WHERE indexdef ILIKE '%hnsw%'")).scalar() == 0
        checks = {r[0] for r in c.execute(text("SELECT conname FROM pg_constraint WHERE contype = 'c'"))}
        assert {"ck_interaction_status", "ck_interaction_source", "ck_interaction_split", "ck_interaction_rating",
                "ck_user_role", "ck_course_tag_kind", "ck_taxonomy_alias_kind", "ck_rec_model_vocab_size",
                "ck_rec_model_embedding_dim", "ck_course_chunk_bm25"} <= checks
        types = dict(c.execute(text("SELECT table_name || '.' || column_name, data_type FROM information_schema.columns "
                                    "WHERE table_name LIKE 'recommendation_%' AND column_name IN ('weights', 'components')")).all())
        assert types == {"recommendation_runs.weights": "jsonb", "recommendation_items.components": "jsonb"}
        dims = dict(c.execute(text("SELECT c.relname || '.' || a.attname, format_type(a.atttypid, a.atttypmod) "
                                   "FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
                                   "WHERE a.attname = 'embedding' AND c.relkind = 'r'")).all())
        assert dims == {"course_chunks.embedding": "vector(1024)", "learner_profile_chunks.embedding": "vector(1024)"}
    assert "similar" not in client.get("/api/courses/1").json()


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
