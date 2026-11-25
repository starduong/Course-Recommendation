"""Unit test cho tầng giải thích LLM – không gọi mạng, không cần database (Gemini được giả lập)."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.services import llm_explainer as L

PREV = "Excel Skills for Business: Intermediate II"
PREV_OTHER = "Excel Skills for Business: Intermediate I"   # chuỗi con của PREV nhưng là khóa KHÁC
TITLE = "Excel Skills for Business: Advanced"


def _item(**kw):
    item = {
        "reasons": [
            {"component": "chuyen", "contribution": 3.0, "text": "...",
             "evidence": {"from_course": PREV, "transition_pct": 52.7}},
            {"component": "ncf", "contribution": 2.0, "text": "...", "evidence": {"z": 2.9}},
            {"component": "ho_so", "contribution": 0.2, "text": "...",
             "evidence": {"cosine": 0.61, "percentile": 83, "z": 0.7}},
            {"component": "pho_bien", "contribution": 0.1, "text": "...", "evidence": {"learners": 1544}},
        ],
        "skills_to_gain": ["Data Processing", "Financial Analysis", "Excel 365"],
        "interests_matched": ["Data Analysis"],
        "missing_prerequisite_skills": [],
        "career_alignment": {"cosine": 0.5, "percentile": 70, "level": "Trung bình"},
        "context": {"next_in_series": True, "series": "Excel Skills for Business", "series_order": 4, "n_history": 3},
    }
    item.update(kw)
    return item


COURSE = SimpleNamespace(title=TITLE, level="INTERMEDIATE", domain="Business")


@pytest.fixture
def facts():
    return L.build_facts(_item(), COURSE, "Data analyst at a bank", ["Data Analysis", "Math"])


@pytest.fixture(autouse=True)
def titles():
    L.set_catalog_titles({TITLE, PREV, PREV_OTHER, "Foundations: Data, Data, Everywhere"})


def out(summary, *bullets, rank=1):
    return L._ItemOut(rank=rank, summary=summary, bullets=list(bullets))


# ------------------------------------------------------------------ facts
def test_build_facts_is_anonymous_ordered_and_rounded(facts):
    c = facts["course"]
    assert [s["type"] for s in c["signals"]] == ["transition", "similar_learners", "profile_match", "popular"]
    assert [s["importance"] for s in c["signals"]] == [1, 2, 3, 4]
    assert c["signals"][0]["percent"] == 52.7
    assert c["signals"][1]["strength"] == "rất cao"          # z = 2.9
    assert c["signals"][2]["top_percent"] == 17               # 100 - percentile 83
    assert c["next_in_series"] == {"series": "Excel Skills for Business", "order": 4}
    assert c["career_fit"] == "trung bình"
    assert "rank" not in c                                     # để cache dùng chung giữa các vị trí
    assert set(facts["learner"]) == {"career_goal", "interests", "n_courses_learned"}  # không email/tên/id


def test_cache_key_stable_and_sensitive(facts):
    k = L.cache_key(facts, "m", "v1")
    assert k == L.cache_key(dict(reversed(list(facts.items()))), "m", "v1")
    assert k != L.cache_key(facts, "m", "v2") and k != L.cache_key(facts, "m2", "v1")


# ------------------------------------------------------------------ validator
def test_validator_accepts_faithful_text(facts):
    o = out("52.7% người học “Excel Skills for Business: Intermediate II” đã học tiếp ngay khóa này.",
            "Đây là khóa thứ 4 trong chuỗi “Excel Skills for Business” mà bạn đang theo học.",
            "Khóa này thuộc top 17% phù hợp nhất với hồ sơ của bạn, với 1.544 người học đã chọn.",
            "Bạn sẽ có thêm Data Processing và Excel 365, rất hợp với 2 sở thích của bạn.")
    assert L.validate(o, facts, L._CATALOG_TITLES) is None


@pytest.mark.parametrize("summary,expected", [
    ("Có 45% người học khóa trước đã học tiếp khóa này.", "number_mismatch"),           # bịa số
    ("Khóa này nằm trong top 83% phù hợp với bạn.", "number_mismatch"),                  # dùng percentile thô
    ("Khóa này có cosine rất cao với hồ sơ của bạn.", "banned_term"),
    ("Khóa này thuộc top_percent 17% phù hợp nhất với bạn.", "banned_term"),            # lộ tên trường JSON
    ("Bạn nên học “Machine Learning Specialization” trước.", "unknown_quoted_name"),
    ("Khóa này rất giống Excel Skills for Business: Intermediate I mà bạn biết.", "foreign_course_title"),
    ("Có 52.7% người học khóa", "structure:incomplete_sentence"),                       # câu bị cụt
])
def test_validator_rejects(facts, summary, expected):
    assert L.validate(out(summary, "Bạn sẽ có thêm Data Processing."), facts, L._CATALOG_TITLES) == expected


def test_validator_structure(facts):
    assert L.validate(out("Ổn.",), facts, L._CATALOG_TITLES) == "structure:empty"
    assert L.validate(out(" ".join(["từ"] * 50) + ".", "Ý."), facts, L._CATALOG_TITLES) == "structure:too_long"


def test_number_parsing_thousands_and_decimals():
    assert L._numbers_in("1.544 người, 52,7% và 9987") == [(1544.0, False), (52.7, True), (9987.0, False)]


# ------------------------------------------------------------------ ranks
def test_parse_ranks():
    assert L.parse_ranks("1-5") == [1, 2, 3, 4, 5]
    assert L.parse_ranks("6-10,12") == [6, 7, 8, 9, 10, 12]
    for bad in ("", "a-b", "1-30", "0"):
        with pytest.raises(L.AppError):
            L.parse_ranks(bad)


# ------------------------------------------------------------------ điều phối (Gemini giả lập)
@pytest.fixture
def svc(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "llm_explain_enabled", True)
    monkeypatch.setattr(s, "gemini_api_key", SecretStr("test"))
    return L.ExplanationService()


def test_disabled_returns_template(monkeypatch, facts):
    monkeypatch.setattr(get_settings(), "llm_explain_enabled", False)
    r = L.ExplanationService().explain_facts(None, [(1, 10, facts)], use_cache=False)
    assert r[0]["source"] == "template" and r[0]["reason"] == "disabled"


def test_llm_ok_and_validation_fallback(svc, monkeypatch, facts):
    def fake(payload):
        assert [it["rank"] for it in payload["items"]] == [1, 2]
        return "fake-model", [out("52.7% người học “Excel Skills for Business: Intermediate II” học tiếp khóa này.",
                                  "Bạn sẽ có thêm Data Processing.", rank=1),
                              out("Có 99% người học chọn khóa này.", "Ý phụ.", rank=2)], 1234.0
    monkeypatch.setattr(svc.gemini, "generate", fake)
    r = svc.explain_facts(None, [(1, 10, facts), (2, 11, facts | {"x": 1})], use_cache=False)
    assert r[0]["source"] == "llm" and r[0]["model"] == "fake-model"
    assert r[1]["source"] == "template" and r[1]["reason"] == "validation:number_mismatch"
    st = svc.status()
    assert st["faithfulness_rate"] == 0.5 and st["latency_ms"]["n"] == 1


def test_unavailable_falls_back(svc, monkeypatch, facts):
    def boom(payload):
        raise L.LlmUnavailable("m:overloaded")
    monkeypatch.setattr(svc.gemini, "generate", boom)
    r = svc.explain_facts(None, [(1, 10, facts)], use_cache=False)
    assert r[0]["source"] == "template" and r[0]["reason"].startswith("unavailable")


def test_slow_llm_returns_pending_then_shares_inflight(svc, monkeypatch, facts):
    calls = []

    def slow(payload):
        calls.append(1)
        time.sleep(0.6)
        return "m", [out("Bạn sẽ có thêm Data Processing.", "Khóa này hợp với bạn.")], 600.0
    monkeypatch.setattr(svc.gemini, "generate", slow)
    r = svc.explain_facts(None, [(1, 10, facts)], use_cache=False, wait_s=0.1)
    assert r[0]["source"] == "pending"
    r2 = svc.explain_facts(None, [(1, 10, facts)], use_cache=False, wait_s=2)  # dùng lại lời gọi đang chạy
    assert r2[0]["source"] == "llm" and len(calls) == 1


def test_batches_split_by_batch_size(svc, monkeypatch, facts):
    monkeypatch.setattr(get_settings(), "llm_batch_size", 2)
    sizes = []

    def fake(payload):
        sizes.append(len(payload["items"]))
        return "m", [out("Bạn sẽ có thêm Data Processing.", "Khóa này hợp với bạn.", rank=it["rank"])
                     for it in payload["items"]], 10.0
    monkeypatch.setattr(svc.gemini, "generate", fake)
    rows = [(i, 100 + i, facts | {"i": i}) for i in range(1, 6)]
    r = svc.explain_facts(None, rows, use_cache=False)
    assert sorted(sizes) == [1, 2, 2] and all(x["source"] == "llm" for x in r)


def test_model_guard_rate_limit_and_breaker():
    g = L._ModelGuard(rpm=2, failures=2, cooldown=60)
    assert g.try_acquire() is None and g.try_acquire() is None
    assert g.try_acquire() == "rate_limited_local"
    g2 = L._ModelGuard(rpm=10, failures=2, cooldown=60)
    g2.report(False)
    assert g2.try_acquire() is None
    g2.report(False)
    assert g2.try_acquire() == "circuit_open"


def test_recent_failure_is_not_retried_immediately(svc, monkeypatch, facts):
    """Poll lại ngay sau khi lời gọi nền thất bại → dùng kết quả vừa có, không đốt thêm quota."""
    calls = []

    def boom(payload):
        calls.append(1)
        raise L.LlmUnavailable("m:overloaded")
    monkeypatch.setattr(svc.gemini, "generate", boom)
    svc.explain_facts(None, [(1, 10, facts)], use_cache=False)
    r = svc.explain_facts(None, [(1, 10, facts)], use_cache=False)
    assert r[0]["source"] == "template" and len(calls) == 1


def test_cache_roundtrip_postgres(svc, monkeypatch, facts):
    """Lời gọi nền ghi cache (ON CONFLICT DO NOTHING) → lần sau là 'cache', không gọi LLM. Dọn dữ liệu sau test."""
    from sqlalchemy import delete, select

    from app.db import models as M
    from app.db.session import SessionLocal, ping
    if not ping()[0]:
        pytest.skip("PostgreSQL không chạy")
    f = facts | {"_pytest": time.time()}   # key riêng cho test
    calls = []

    def fake(payload):
        calls.append(1)
        return "fake-model", [out("Bạn sẽ có thêm Data Processing.", "Khóa này hợp với bạn.")], 50.0
    monkeypatch.setattr(svc.gemini, "generate", fake)
    with SessionLocal() as db:
        cid = db.scalar(select(M.Course.id).limit(1))
        key = L.cache_key(f, get_settings().gemini_model, get_settings().llm_prompt_version)
        try:
            assert svc.explain_facts(db, [(1, cid, f)])[0]["source"] == "llm"
            svc._recent.clear()
            r = svc.explain_facts(db, [(3, cid, f)])           # rank khác, cùng dữ kiện → dùng chung cache
            assert r[0]["source"] == "cache" and r[0]["bullets"] == ["Khóa này hợp với bạn."] and len(calls) == 1
            assert db.scalar(select(M.LlmExplanation.hits).where(M.LlmExplanation.cache_key == key)) == 1
        finally:
            db.execute(delete(M.LlmExplanation).where(M.LlmExplanation.cache_key == key))
            db.commit()
