"""Ràng buộc Ngành → ISCED-F 2013 và Mục tiêu nghề → O*NET-SOC 2019 (docs/TAXONOMY.md).

Yêu cầu: đã chạy `python -m scripts.migrate_taxonomy apply`.
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app.db import models as M
from app.db.session import SessionLocal, engine, ping
from app.main import app
from app.services import taxonomy_service as T

pytestmark = pytest.mark.skipif(not ping()[0] or "isced_fields" not in inspect(engine).get_table_names(),
                                reason="DB chưa sẵn sàng hoặc chưa chạy migrate_taxonomy")


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def ix():
    with SessionLocal() as db:
        return T.index(db)


def _register(client) -> dict:
    email = f"pytest_{uuid.uuid4().hex[:10]}@example.com"
    r = client.post("/api/auth/register", json={"email": email, "password": "Pytest123", "full_name": "Py Test"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---------------------------------------------------------------- chuẩn hóa chữ: giống hệt notebook (cell 16)
@pytest.mark.parametrize("raw,key", [
    ("Software Engineering", "software engineering"), ("B.Sc. in Computer Science", "computer science"),
    ("MBA", "business administration"), ("accounting ", "accounting"),
    ("Bachelor's degree in Data Science", "data science"), ("math", "mathematics"), ("Arts & Design", "arts and design"),
])
def test_nganh_key_matches_notebook(raw, key):
    assert T.nganh_key(raw) == key


def test_catalog_sizes(ix):
    assert len(ix.isced) == 110 and sum(r.selectable for r in ix.isced.values()) == 109
    assert not ix.isced["9999"].selectable
    assert len(ix.onet) == 1016 and len(ix.majors) == 23
    assert set(T.QUY_TAC_NGANH.values()) <= set(ix.isced)


# ---------------------------------------------------------------- khớp tất định
@pytest.mark.parametrize("text,code,method", [
    ("MBA", "0413", "rule"), ("Computer Science", "0613", "rule"), ("Data Science", "0688", "rule"),
    ("Statistics", "0542", "rule"), ("0613", "0613", "code"),
])
def test_resolve_field(ix, text, code, method):
    m = T.resolve_field(ix, text)
    assert m and m.isced_code == code and m.method == method


def test_resolve_field_never_returns_unknown(ix):
    for text in ("University", "Ph.D.", "dissertation", "9999", "qwzx unknown"):
        m = T.resolve_field(ix, text)
        assert m is None or m.isced_code != "9999"


def test_resolve_career(ix):
    m = T.resolve_career(ix, "Software Developers")
    assert m.method == "exact_title" and m.onet_code == "15-1252.00" and m.soc_major == "15-0000"
    m = T.resolve_career(ix, "15-2051")
    assert m.method == "code" and m.onet_code == "15-2051.00"
    # câu tự do trong dữ liệu → bảng tra từ notebook Kaggle
    m = T.resolve_career(ix, "new Data Scientist career")
    assert m and m.method == "dataset_map" and m.onet_code == "15-2051.00"


def test_alt_title_unique_only(ix):
    unique = next(k for k, cs in ix.alt_by_key.items() if len(cs) == 1 and k not in ix.onet_by_key
                  and k not in ix.career_alias)
    m = T.resolve_career(ix, unique)
    assert m.method == "alt_title" and m.onet_code in ix.alt_by_key[unique]
    shared = next((k for k, cs in ix.alt_by_key.items() if len(cs) > 1 and k not in ix.onet_by_key
                   and k not in ix.career_alias), None)
    if shared:
        assert T.resolve_career(ix, shared) is None      # chức danh thuộc nhiều nghề → không tự gán


# ---------------------------------------------------------------- API tìm ứng viên
def test_search_endpoints(client):
    r = client.get("/api/meta/taxonomy/isced/search", params={"q": "MBA", "semantic": False}).json()
    assert r["items"][0]["code"] == "0413" and r["items"][0]["match"] == "rule"
    assert all(it["code"] != "9999" for it in r["items"])
    r = client.get("/api/meta/taxonomy/onet/search", params={"q": "Software Developers", "semantic": False}).json()
    assert r["items"][0]["code"] == "15-1252.00" and r["items"][0]["match"] == "exact_title"
    assert any(m["code"] == "15-0000" for m in r["soc_majors"])
    assert len(client.get("/api/meta/taxonomy/isced").json()) == 109
    assert len(client.get("/api/meta/taxonomy/soc-majors").json()) == 23


def test_semantic_candidates(client):
    r = client.get("/api/meta/taxonomy/isced/search", params={"q": "deep learning research"}).json()
    if not r["semantic_used"]:
        pytest.skip("encoder / vector chưa sẵn sàng")
    assert any(it["match"] == "semantic" for it in r["items"])
    r = client.get("/api/meta/taxonomy/onet/search", params={"q": "build mobile apps for a startup"}).json()
    assert len([it for it in r["items"] if it["match"] == "semantic"]) >= 1


# ---------------------------------------------------------------- lưu hồ sơ có ràng buộc
def test_profile_code_sets_canonical_text(client):
    h = _register(client)
    p = client.put("/api/me/profile", headers=h, json={
        "field_isced_code": "0613", "field_input": "Software Engg", "field_match": "semantic",
        "career_onet_code": "15-2051.00", "career_soc_major": "15-0000", "career_input": "data scientist"}).json()
    assert p["field_of_study"] == "Software and applications development and analysis"
    assert p["career_goal"] == "Data Scientists"
    t = p["taxonomy"]
    assert t["field_isced"]["code"] == "0613" and t["field_isced"]["broad_code"] == "06" and t["field_state"] == "ok"
    assert t["field_input"] == "Software Engg" and t["field_match"] == "semantic"
    assert t["career_onet"]["code"] == "15-2051.00" and t["career_soc_major"]["code"] == "15-0000"
    assert "Field of study: Software and applications development and analysis" in p["profile_text"]


def test_profile_free_text_must_resolve(client):
    h = _register(client)
    p = client.put("/api/me/profile", headers=h, json={"field_of_study": "Finance", "career_goal": "Web Developers"}).json()
    assert p["taxonomy"]["field_isced"]["code"] == "0412" and p["taxonomy"]["field_match"] == "rule"
    assert p["taxonomy"]["career_onet"]["code"] == "15-1254.00"
    r = client.put("/api/me/profile", headers=h, json={"field_of_study": "qwzx not a field"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "taxonomy_unresolved"
    assert r.json()["error"]["details"]["field"] == "field_of_study"
    # lỗi → không ghi gì
    assert client.get("/api/me/profile", headers=h).json()["taxonomy"]["field_isced"]["code"] == "0412"


@pytest.mark.parametrize("body", [
    {"field_isced_code": "9999"},                                                   # Field unknown không chọn được
    {"field_isced_code": "1234"},                                                   # ngoài danh mục
    {"career_onet_code": "99-9999.00"},
    {"career_onet_code": "15-1252.00", "career_soc_major": "13-0000"},              # nghề và nhóm không khớp
    {"career_soc_major": "98-0000"},
])
def test_profile_rejects_codes_outside_catalog(client, body):
    h = _register(client)
    r = client.put("/api/me/profile", headers=h, json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == "taxonomy_unresolved", r.text


def test_profile_soc_major_only(client):
    h = _register(client)
    p = client.put("/api/me/profile", headers=h, json={"career_soc_major": "15-0000", "career_input": "career change to IT"}).json()
    assert p["career_goal"] == "Computer and Mathematical Occupations"
    assert p["taxonomy"]["career_onet"] is None and p["taxonomy"]["career_match"] == "soc_major"


def test_dataset_user_text_kept_when_unchanged():
    """Tài khoản dataset: lưu lại cùng mã (không chọn lại) → giữ chữ gốc để vector User Profile khớp notebook.
    Chạy trên session rồi rollback – không ghi gì vào tài khoản dataset."""
    with SessionLocal() as db:
        p = (db.query(M.LearnerProfile).join(M.User, M.User.id == M.LearnerProfile.user_id)
             .join(M.IscedField, M.IscedField.code == M.LearnerProfile.field_isced_code)
             .filter(M.User.is_dataset_user, M.LearnerProfile.field_of_study != M.IscedField.name).first())
        if p is None:
            pytest.skip("không có tài khoản dataset có chữ gốc khác tên chuẩn")
        text, code = p.field_of_study, p.field_isced_code
        T.apply_field(db, p, code, text, None, None)
        assert (p.field_of_study, p.field_isced_code) == (text, code)
        T.apply_field(db, p, None, text, None, None)          # client cũ chỉ gửi chữ không đổi
        assert (p.field_of_study, p.field_isced_code) == (text, code)
        T.apply_field(db, p, code, text, "re-picked", "browse")  # người học chọn lại → đổi sang tên chuẩn
        assert p.field_of_study == db.get(M.IscedField, code).name and p.field_match == "browse"
        db.rollback()


def test_legacy_text_must_be_reselected():
    """Chữ cũ ngoài danh mục (legacy_text) không được giữ khi lưu: gửi lại đúng chữ đó → 422; để trống → xóa.
    Chạy trên session rồi rollback."""
    from app.core.errors import AppError
    with SessionLocal() as db:
        p = db.query(M.LearnerProfile).filter(M.LearnerProfile.career_goal.is_not(None),
                                              M.LearnerProfile.career_onet_code.is_(None),
                                              M.LearnerProfile.career_soc_major.is_(None)).first()
        if p is None:
            pytest.skip("không có hồ sơ chữ cũ ngoài danh mục")
        with pytest.raises(AppError) as e:
            T.apply_career(db, p, None, None, p.career_goal, None, None)
        assert e.value.code == "taxonomy_unresolved"
        T.apply_career(db, p, None, None, None, None, None)
        assert p.career_goal is None
        db.rollback()


def test_profile_chunks_use_onet_description(client):
    """Mục tiêu nghề → chunk "career" của mô hình = mô tả nghề O*NET (không phải tên nghề)."""
    from app.services.hybrid_service import profile_chunk_texts
    h = _register(client)
    client.put("/api/me/profile", headers=h, json={"career_onet_code": "15-2051.00", "career_soc_major": "15-0000"})
    uid = client.get("/api/auth/me", headers=h).json()["id"]
    with SessionLocal() as db:
        texts, src = profile_chunk_texts(db, db.get(M.LearnerProfile, uid))
        desc = db.get(M.OnetOccupation, "15-2051.00").description
    assert texts["career"] == desc and texts["career"] != "Data Scientists" and src["career"] == "onet_occupations.description"
