"""Ràng buộc Ngành → CIP 2020 và Mục tiêu nghề → O*NET-SOC 2019 (docs/TAXONOMY.md).

Yêu cầu: đã chạy `python -m scripts.migrate_taxonomy apply`.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text as sql_text
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select

from app.db import models as M
from app.db.session import SessionLocal, engine, ping
from app.main import app
from app.services import taxonomy_service as T

pytestmark = pytest.mark.skipif(not ping()[0] or "cip_programs" not in inspect(engine).get_table_names(),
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
    assert len(ix.cip) == 2325 and sum(r.selectable for r in ix.cip.values()) == 2143
    assert not ix.cip["21.0101"].selectable                     # mã Reserved
    assert all(ix.cip[c].selectable for c in T.QUY_TAC_NGANH.values())
    assert len(ix.onet) == 1016 and len(ix.majors) == 23


def test_rules_agree_with_notebook_map():
    """Quy ước dự án không được lệch bảng tra ngành → CIP của notebook (nganh_cip.json)."""
    import json
    from pathlib import Path
    nb = json.loads((Path(__file__).resolve().parents[1] / "data" / "taxonomy" / "nganh_cip.json").read_text("utf-8"))
    for raw, v in nb.items():
        k = T.nganh_key(raw)
        if k in T.QUY_TAC_NGANH:
            assert T.QUY_TAC_NGANH[k] == v["cip"], raw


def test_every_notebook_field_resolves_to_notebook_code(ix):
    import json
    from pathlib import Path
    nb = json.loads((Path(__file__).resolve().parents[1] / "data" / "taxonomy" / "nganh_cip.json").read_text("utf-8"))
    for raw, v in nb.items():
        m = T.resolve_field(ix, raw)
        assert m and m.cip_code == v["cip"], (raw, m)


# ---------------------------------------------------------------- khớp tất định
@pytest.mark.parametrize("text,code,method", [
    ("MBA", "52.0201", "rule"), ("Computer Science", "11.0701", "rule"), ("Data Science", "30.7001", "rule"),
    ("Statistics", "27.0501", "rule"), ("11.0701", "11.0701", "code"), ("110701", "11.0701", "code"),
    ("Sustainable Development", "03.0104", "dataset_map"), ("Cognitive Science", "30.2501", "exact_name"),
    ("Registered Nurse", "51.3801", "exact_name"),
])
def test_resolve_field(ix, text, code, method):
    m = T.resolve_field(ix, text)
    assert m and m.cip_code == code and m.method == method, m


def test_resolve_field_never_returns_unselectable(ix):
    for text in ("University", "Ph.D.", "dissertation", "21.0101", "01.1004", "Reserved", "qwzx unknown"):
        m = T.resolve_field(ix, text)
        assert m is None or ix.cip[m.cip_code].selectable, (text, m)


def test_resolve_career(ix):
    m = T.resolve_career(ix, "Software Developers")
    assert m.method == "exact_title" and m.onet_code == "15-1252.00" and m.soc_major == "15-0000"
    m = T.resolve_career(ix, "15-2051")
    assert m.method == "code" and m.onet_code == "15-2051.00"
    # câu tự do trong dữ liệu → bảng tra mục tiêu của notebook (mo_ta_nghe.json)
    m = T.resolve_career(ix, "IT professional development")
    assert m and m.method == "dataset_map" and m.onet_code == "15-1232.00"
    # câu mơ hồ ngoài bảng tra notebook → không tự gán (trước đây bảng Kaggle gán tới nhóm / nghề đoán)
    assert T.resolve_career(ix, "apply to your work") is None


def test_every_notebook_goal_resolves_to_notebook_occupation(ix):
    """Như ngành: mọi mục tiêu gốc trong mo_ta_nghe.json ra đúng nghề notebook đã dùng làm mô tả."""
    import json
    from pathlib import Path
    nb = json.loads((Path(__file__).resolve().parents[1] / "data" / "taxonomy" / "mo_ta_nghe.json").read_text("utf-8"))
    for raw, v in nb.items():
        m = T.resolve_career(ix, raw)
        assert m and m.onet_code and ix.onet[m.onet_code].title == v["ten"], (raw, m)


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
    r = client.get("/api/meta/taxonomy/cip/search", params={"q": "MBA"}).json()
    assert r["items"][0]["code"] == "52.0201" and r["items"][0]["match"] == "rule"
    assert r["items"][0]["family_code"] == "52" and r["items"][0]["definition"]
    r = client.get("/api/meta/taxonomy/cip/search", params={"q": "nursing"}).json()
    assert all(it["code"].startswith(("51", "60")) or "nurs" in (it["title"] + it["definition"]).lower() for it in r["items"])
    r = client.get("/api/meta/taxonomy/onet/search", params={"q": "Software Developers"}).json()
    assert r["items"][0]["code"] == "15-1252.00" and r["items"][0]["match"] == "exact_title"
    assert "soc_majors" not in r                     # không còn lựa chọn "chỉ nhóm nghề"
    fams = client.get("/api/meta/taxonomy/cip/families").json()
    assert sum(f["n_programs"] for f in fams) == 2143 and all(len(f["code"]) == 2 for f in fams)
    progs = client.get("/api/meta/taxonomy/cip", params={"family": "11"}).json()
    assert progs and all(p["family_code"] == "11" and "definition" not in p for p in progs)
    assert len(client.get("/api/meta/taxonomy/soc-majors").json()) == 23


@pytest.mark.parametrize("q", ["asdfgh", "qwerty zxcv", "xyzzy data", "lorem ipsum dolor"])
def test_search_needs_real_word_match(client, q):
    """Không gợi ý gần nghĩa (bge-m3): chữ gõ bừa → danh sách trống, không trả mục không liên quan."""
    for path in ("/api/meta/taxonomy/cip/search", "/api/meta/taxonomy/onet/search"):
        r = client.get(path, params={"q": q}).json()
        assert r["items"] == [] and "semantic_used" not in r, (path, q, r["items"][:3])


def test_search_items_contain_typed_words(client):
    """Mọi ứng viên đều khớp chữ (mỗi từ gõ vào là đầu một từ trong tên / series / định nghĩa / chức danh)."""
    r = client.get("/api/meta/taxonomy/cip/search", params={"q": "data sci"}).json()
    assert r["items"] and all(it["match"] != "semantic" for it in r["items"])
    for it in r["items"]:
        words = set(T._tokens(" ".join([it["title"], it.get("series_title") or "", it.get("definition") or ""]).lower()))
        assert all(any(w.startswith(t) for w in words) for t in ("data", "sci")), it["title"]
    r = client.get("/api/meta/taxonomy/onet/search", params={"q": "software"}).json()
    assert r["items"] and all(it["match"] != "semantic" for it in r["items"])
    assert all("software" in (it["title"] + " " + (it["via"] or "")).lower() for it in r["items"])


# ---------------------------------------------------------------- lưu hồ sơ có ràng buộc
def test_profile_code_sets_canonical_text(client):
    h = _register(client)
    p = client.put("/api/me/profile", headers=h, json={
        "field_cip_code": "14.0903", "field_input": "Software Engg", "field_match": "lexical",
        "career_onet_code": "15-2051.00", "career_soc_major": "15-0000", "career_input": "data scientist"}).json()
    assert p["field_of_study"] == "Computer Software Engineering"
    assert p["career_goal"] == "Data Scientists"
    t = p["taxonomy"]
    assert t["field_cip"]["code"] == "14.0903" and t["field_cip"]["family_code"] == "14" and t["field_state"] == "ok"
    assert t["field_input"] == "Software Engg" and t["field_match"] == "lexical"
    assert t["career_onet"]["code"] == "15-2051.00" and t["career_soc_major"]["code"] == "15-0000"
    assert "Field of study: Computer Software Engineering" in p["profile_text"]


def test_profile_free_text_must_resolve(client):
    h = _register(client)
    p = client.put("/api/me/profile", headers=h, json={"field_of_study": "Finance", "career_goal": "Web Developers"}).json()
    assert p["taxonomy"]["field_cip"]["code"] == "52.0801" and p["taxonomy"]["field_match"] == "rule"
    assert p["taxonomy"]["career_onet"]["code"] == "15-1254.00"
    r = client.put("/api/me/profile", headers=h, json={"field_of_study": "qwzx not a field"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "taxonomy_unresolved"
    assert r.json()["error"]["details"]["field"] == "field_of_study"
    # lỗi → không ghi gì
    assert client.get("/api/me/profile", headers=h).json()["taxonomy"]["field_cip"]["code"] == "52.0801"


@pytest.mark.parametrize("body", [
    {"field_cip_code": "21.0101"},                                                  # mã Reserved
    {"field_cip_code": "01.1004"},                                                  # "Moved to" ở CIP 2020
    {"field_cip_code": "99.1234"},                                                  # ngoài danh mục
    {"career_onet_code": "99-9999.00"},
    {"career_onet_code": "15-1252.00", "career_soc_major": "13-0000"},              # nghề và nhóm không khớp
    {"career_soc_major": "98-0000"},
    {"career_soc_major": "15-0000"},                                                # chỉ nhóm nghề: không nhận
])
def test_profile_rejects_codes_outside_catalog(client, body):
    h = _register(client)
    r = client.put("/api/me/profile", headers=h, json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == "taxonomy_unresolved", r.text


def test_profile_text_always_canonical():
    """Mọi hồ sơ (dataset + web): có chữ thì có mã, và chữ = tên chuẩn của mã (CIP / nghề O*NET). Mục tiêu luôn là
    1 nghề; nhóm SOC major = 2 chữ số đầu của mã nghề. Chữ gốc nằm ở *_input."""
    with SessionLocal() as db:
        q = lambda sql: db.execute(sql_text(sql)).scalar()  # noqa: E731
        assert q("SELECT count(*) FROM learner_profiles WHERE field_of_study IS NOT NULL AND field_cip_code IS NULL") == 0
        assert q("SELECT count(*) FROM learner_profiles WHERE career_goal IS NOT NULL AND career_onet_code IS NULL") == 0
        assert q("SELECT count(*) FROM learner_profiles WHERE career_soc_major IS NOT NULL AND career_onet_code IS NULL") == 0
        assert q("SELECT count(*) FROM learner_profiles p JOIN cip_programs c ON c.code = p.field_cip_code "
                 "WHERE p.field_of_study IS DISTINCT FROM c.title") == 0
        assert q("SELECT count(*) FROM learner_profiles p JOIN onet_occupations o ON o.code = p.career_onet_code "
                 "WHERE p.career_goal IS DISTINCT FROM o.title OR p.career_soc_major IS DISTINCT FROM o.soc_major") == 0
        names = {r[0] for r in db.execute(sql_text("SELECT conname FROM pg_constraint WHERE conname LIKE 'ck_profile_%'"))}
        assert {"ck_profile_field_coded", "ck_profile_career_onet", "ck_profile_major_from_onet"} <= names
        assert "ck_profile_career_coded" not in names


def test_existing_selection_is_returned_for_display(client):
    """Tài khoản dataset đã có mã: GET /me/profile trả đủ mã + tên + thứ bậc để giao diện hiện ô đã chọn
    (không hiện khung tìm); lưu lại không đổi gì thì giữ nguyên mã và tên chuẩn."""
    with SessionLocal() as db:
        u = db.execute(sql_text(
            "SELECT u.email FROM users u JOIN learner_profiles p ON p.user_id = u.id WHERE u.is_dataset_user "
            "AND p.field_cip_code IS NOT NULL AND p.career_onet_code IS NOT NULL ORDER BY u.id LIMIT 1")).scalar()
    from app.core.security import create_access_token
    with SessionLocal() as db:
        user = db.query(M.User).filter(M.User.email == u).one()
        h = {"Authorization": f"Bearer {create_access_token(user.id, user.role)[0]}"}
    prof = client.get("/api/me/profile", headers=h).json()
    t = prof["taxonomy"]
    assert t["field_state"] == "ok" and t["career_state"] == "ok"
    assert t["field_cip"]["code"] and t["field_cip"]["title"] == prof["field_of_study"] and t["field_cip"]["family_title"]
    assert t["career_onet"]["code"] and t["career_onet"]["title"] == prof["career_goal"]
    assert t["career_soc_major"]["code"] == t["career_onet"]["soc_major"]


def test_profile_chunks_use_descriptions(client):
    """Như notebook ("mô tả thay tên"): chunk "field" = định nghĩa CIP 2020 của mã ngành, chunk "career" = mô tả nghề
    O*NET – không phải tên."""
    from app.services.hybrid_service import profile_chunk_texts
    h = _register(client)
    client.put("/api/me/profile", headers=h, json={"field_cip_code": "30.7001", "career_onet_code": "15-2051.00",
                                                   "career_soc_major": "15-0000"})
    uid = client.get("/api/auth/me", headers=h).json()["id"]
    with SessionLocal() as db:
        texts, src = profile_chunk_texts(db, db.get(M.LearnerProfile, uid))
        desc = db.get(M.OnetOccupation, "15-2051.00").description
        cip_def = db.get(M.CipProgram, "30.7001").definition
    assert texts["career"] == desc and texts["career"] != "Data Scientists" and src["career"] == "onet_occupations.description"
    assert texts["field"] == cip_def and texts["field"] != "Data Science, General" and src["field"] == "cip_programs.definition"


def test_onet_browse_lists_all_1016_occupations(client):
    """Duyệt nghề: 23 nhóm SOC major chỉ là bước chọn nhóm; tổng số nghề = 1.016 nghề O*NET-SOC 2019."""
    majors = client.get("/api/meta/taxonomy/soc-majors").json()
    assert len(majors) == 23 and sum(m["n_occupations"] for m in majors) == 1016
    assert len(client.get("/api/meta/taxonomy/onet").json()) == 1016
    it = client.get("/api/meta/taxonomy/onet", params={"major": "15-0000"}).json()
    assert len(it) == next(m["n_occupations"] for m in majors if m["code"] == "15-0000")
    assert all(o["soc_major"] == "15-0000" for o in it) and any(o["code"] == "15-2051.00" for o in it)
    assert client.get("/api/meta/taxonomy/onet", params={"major": "15"}).status_code == 422


def test_onet_codes_follow_soc_2018():
    """1.016 nghề O*NET-SOC 2019 = 867 nghề chi tiết SOC 2018 (đuôi .00) + 149 nghề con O*NET (đuôi .01…);
    nghề chi tiết = 7 ký tự đầu của mã, nhóm lớn = 2 chữ số đầu; mọi nghề con đều có nghề gốc .00."""
    with SessionLocal() as db:
        q = lambda sql: db.execute(sql_text(sql)).scalar()  # noqa: E731
        assert q("SELECT count(*) FROM onet_occupations WHERE code LIKE '%.00'") == 867
        assert q("SELECT count(*) FROM onet_occupations WHERE code NOT LIKE '%.00'") == 149
        assert q("SELECT count(DISTINCT soc_detailed) FROM onet_occupations") == 867
        assert q("SELECT count(*) FROM onet_occupations WHERE soc_detailed <> left(code, 7) "
                 "OR soc_major <> left(code, 2) || '-0000'") == 0
        assert q("SELECT count(*) FROM onet_occupations o WHERE NOT EXISTS "
                 "(SELECT 1 FROM onet_occupations b WHERE b.code = o.soc_detailed || '.00')") == 0
        cols = {r[0] for r in db.execute(sql_text(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'onet_occupations'"))}
        assert not {"soc_minor", "soc_broad"} & cols      # cấp SOC không suy được từ mã → không lưu


# ---------------------------------------------------------------- nhiều ngành / nhiều mục tiêu nghề (23/12/2026)
def test_profile_multiple_fields_and_careers(client):
    from app.services.hybrid_service import profile_chunk_texts
    h = _register(client)
    body = {"fields": [{"code": "30.7001", "match": "browse"}, {"code": "11.0701", "input": "comp sci", "match": "lexical"}],
            "careers": [{"code": "15-2051.00"}, {"code": "15-1252.00"}, {"code": "15-2051.00"}],   # trùng → bỏ
            "interests": ["Machine Learning"]}
    p = client.put("/api/me/profile", headers=h, json=body).json()
    assert p["fields_of_study"] == ["Data Science, General", "Computer Science"]
    assert p["field_of_study"] == "Data Science, General"                      # lựa chọn đầu = ngành chính
    assert p["career_goals"] == ["Data Scientists", "Software Developers"] and p["career_goal"] == "Data Scientists"
    t = p["taxonomy"]
    assert [x["field"]["code"] for x in t["fields"]] == ["30.7001", "11.0701"] and t["fields"][1]["input"] == "comp sci"
    assert [x["onet"]["code"] for x in t["careers"]] == ["15-2051.00", "15-1252.00"] and t["max_choices"] == 5
    assert t["careers"][1]["major"]["code"] == "15-0000"
    assert "Field of study: Data Science, General; Computer Science." in p["profile_text"]
    assert p["completeness"] == 75
    uid = client.get("/api/auth/me", headers=h).json()["id"]
    with SessionLocal() as db:
        texts, src = profile_chunk_texts(db, db.get(M.LearnerProfile, uid))
        assert texts["field_2"] == db.get(M.CipProgram, "11.0701").definition and src["field_2"] == "cip_programs.definition"
        assert texts["career_2"] == db.get(M.OnetOccupation, "15-1252.00").description
        ex = db.execute(sql_text("SELECT kind, position, coalesce(cip_code, onet_code) FROM learner_profile_extras "
                                 "WHERE user_id = :u ORDER BY kind, position"), {"u": uid}).all()
        assert [tuple(r) for r in ex] == [("career", 2, "15-1252.00"), ("field", 2, "11.0701")]
    # đổi thứ tự: ngành chính đổi theo, giữ chữ đã gõ của từng mã
    p = client.put("/api/me/profile", headers=h, json={**body, "fields": [{"code": "11.0701"}, {"code": "30.7001"}]}).json()
    assert p["fields_of_study"] == ["Computer Science", "Data Science, General"]
    assert p["taxonomy"]["fields"][0]["input"] == "comp sci" and p["taxonomy"]["field_match"] == "rule"   # "comp sci" khớp quy ước
    # gỡ bớt → bảng bổ sung và chunk field_2 / career_2 bị xóa
    p = client.put("/api/me/profile", headers=h, json={"fields": [{"code": "11.0701"}], "careers": [{"code": "15-1252.00"}]}).json()
    assert p["fields_of_study"] == ["Computer Science"] and p["career_goals"] == ["Software Developers"]
    with SessionLocal() as db:
        assert db.execute(sql_text("SELECT count(*) FROM learner_profile_extras WHERE user_id = :u"), {"u": uid}).scalar() == 0
        keys = set(db.execute(sql_text("SELECT chunk_key FROM learner_profile_chunks WHERE user_id = :u"), {"u": uid}).scalars())
        assert keys == {"field", "career"}


def test_profile_multi_choice_validation(client):
    h = _register(client)
    ok = client.put("/api/me/profile", headers=h, json={"fields": [{"code": "30.7001"}, {"code": "11.0701"}]})
    assert ok.status_code == 200
    # một phần tử ngoài danh mục → 422, không ghi gì (giữ 2 ngành cũ)
    r = client.put("/api/me/profile", headers=h, json={"fields": [{"code": "52.0801"}, {"code": "21.0101"}]})
    assert r.status_code == 422 and r.json()["error"]["details"]["field"] == "fields[1]"
    r = client.put("/api/me/profile", headers=h, json={"careers": [{"text": "qwzx not a job"}]})
    assert r.status_code == 422 and r.json()["error"]["details"]["field"] == "careers[0]"
    assert client.get("/api/me/profile", headers=h).json()["fields_of_study"] == ["Data Science, General", "Computer Science"]
    # quá 5 lựa chọn
    six = [{"code": c} for c in ("30.7001", "11.0701", "52.0801", "52.0301", "27.0501", "14.0903")]
    assert client.put("/api/me/profile", headers=h, json={"fields": six}).status_code == 422
    # chữ khớp tất định vẫn nhận trong danh sách
    p = client.put("/api/me/profile", headers=h, json={"fields": [{"text": "Finance"}, {"code": "52.0301"}]}).json()
    assert p["fields_of_study"] == ["Finance, General", "Accounting"] and p["taxonomy"]["field_match"] == "rule"
    # API cũ (một ngành) thay cả danh sách bằng đúng một ngành
    p = client.put("/api/me/profile", headers=h, json={"field_cip_code": "27.0501"}).json()
    assert p["fields_of_study"] == ["Statistics, General"] and p["taxonomy"]["fields"][0]["field"]["code"] == "27.0501"


def test_definition_endpoints_for_hover_cards(client):
    """Thẻ ngành / nghề trên Profile hiện định nghĩa khi rê chuột: CIP kèm định nghĩa, O*NET kèm mô tả đầy đủ (không cắt
    300 ký tự như danh sách); mã sai định dạng không lẫn với /search, /families; mã không có → 404."""
    c = client.get("/api/meta/taxonomy/cip/30.7001").json()
    assert c["title"] == "Data Science, General" and c["definition"].startswith("A program that")
    o = client.get("/api/meta/taxonomy/onet/15-2051.00").json()
    assert o["title"] == "Data Scientists" and o["soc_major_name"] and o["description"]
    with SessionLocal() as db:
        code, full = db.execute(select(M.OnetOccupation.code, M.OnetOccupation.description)
                                .order_by(func.length(M.OnetOccupation.description).desc()).limit(1)).one()
    assert len(full) > 300 and client.get(f"/api/meta/taxonomy/onet/{code}").json()["description"] == full
    assert client.get("/api/meta/taxonomy/cip/99.9999").status_code == 404
    assert client.get("/api/meta/taxonomy/onet/99-9999.99").status_code == 404
    assert client.get("/api/meta/taxonomy/cip/families").status_code == 200
    assert client.get("/api/meta/taxonomy/cip/abc").status_code == 422
