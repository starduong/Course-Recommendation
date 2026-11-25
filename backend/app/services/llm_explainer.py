"""Tầng giải thích bằng LLM (Gemini) – diễn đạt lại dữ kiện engine đã tính thành câu tự nhiên.

Nguyên tắc (docs/LLM_EXPLANATION_PLAN.md):
- Engine là nguồn sự thật duy nhất. LLM KHÔNG chọn khóa, KHÔNG đổi điểm/xếp hạng, chỉ viết lại `facts`.
- `facts` được rút gọn + ẩn danh (không email, họ tên, user id) và làm tròn đúng như sẽ hiển thị.
- Mọi output đi qua `validate()` (số liệu, tên khóa, thuật ngữ cấm, độ dài). Không đạt → câu mẫu của engine.
- Không bao giờ chặn GET /recommendations: frontend gọi endpoint giải thích riêng sau khi đã hiện danh sách.
- Độ trễ có giới hạn: timeout mỗi lời gọi + deadline tổng; model dự phòng; rate limit tự đặt; circuit breaker; cache DB.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from collections import Counter, deque
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutTimeout
from datetime import datetime, timezone

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.db import models as M

log = logging.getLogger(__name__)

MAX_RANKS_PER_REQUEST = 20
RECENT_TTL_S = 60.0

# ====================================================================== 1. dữ kiện (facts)

def _strength(z: float | None) -> str:
    """Diễn đạt định tính độ mạnh tín hiệu từ z-score (z > 0 vì lý do chỉ sinh khi đóng góp dương)."""
    z = z or 0.0
    return "rất cao" if z >= 2 else "cao" if z >= 1 else "khá" if z >= 0.5 else "vừa phải"


def _signal(reason: dict) -> dict | None:
    ev, comp = reason.get("evidence") or {}, reason["component"]
    if comp == "chuyen":
        return {"type": "transition", "from_course": ev["from_course"], "percent": ev["transition_pct"]}
    if comp == "ncf":
        return {"type": "similar_learners", "strength": _strength(ev.get("z"))}
    if comp == "bge":
        return {"type": "content_similar", "similar_to": ev["similar_to"], "strength": _strength(ev.get("z"))}
    if comp == "bm25":
        return {"type": "shared_terms", "similar_to": ev["similar_to"], "strength": _strength(ev.get("z"))}
    if comp == "ho_so":
        return {"type": "profile_match", "top_percent": max(1, round(100 - ev["percentile"])),
                "strength": _strength(ev.get("z"))}
    if comp == "pho_bien":
        return {"type": "popular", "learners": ev["learners"]}
    return None


CAREER_VI = {"Cao": "cao", "Trung bình": "trung bình", "Thấp": "thấp"}


def build_facts(item: dict, course: M.Course, career_goal: str | None, interests: list[str]) -> dict:
    """Dữ kiện tối thiểu cho một khóa trong Top-K (không chứa rank để cache dùng chung giữa các vị trí)."""
    ctx = item.get("context") or {}
    signals = []
    for r in item.get("reasons", []):
        sg = _signal(r) if r.get("evidence") else None
        if sg:
            signals.append({"importance": len(signals) + 1, **sg})
    career = item.get("career_alignment")
    nis = ({"series": ctx.get("series"), "order": ctx.get("series_order")} if ctx.get("next_in_series") else None)
    return {
        "course": {
            "title": course.title, "level": course.level, "domain": course.domain,
            "signals": signals,
            "skills_to_gain": item.get("skills_to_gain", [])[:6],
            "interests_matched": item.get("interests_matched", [])[:4],
            "missing_prerequisite_skills": item.get("missing_prerequisite_skills", [])[:4],
            "career_fit": CAREER_VI.get(career["level"]) if career else None,
            "next_in_series": nis,
        },
        "learner": {
            "career_goal": (career_goal or "").strip()[:150] or None,
            "interests": [x for x in interests if x.strip()][:6],
            "n_courses_learned": int(ctx.get("n_history", 0)),
        },
    }


def cache_key(facts: dict, model: str, prompt_version: str) -> str:
    raw = json.dumps(facts, ensure_ascii=False, sort_keys=True) + f"|{model}|{prompt_version}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ====================================================================== 2. prompt + schema

SYSTEM_PROMPT = """Bạn là trợ lý giải thích vì sao một hệ thống gợi ý khóa học chọn từng khóa cho người học.
Đầu vào là JSON gồm "learner" (người học) và "items" (các khóa, mỗi khóa có "rank").
Hãy viết cho MỖI khóa một lời giải thích bằng tiếng Việt, giọng thân thiện, xưng "bạn", ngắn gọn.

QUY TẮC BẮT BUỘC:
1. Chỉ dùng dữ kiện có trong JSON. Không thêm lý do, số liệu, kỹ năng hay tên khóa học nào khác.
2. Con số phải giữ NGUYÊN như đầu vào (không làm tròn lại, không đổi sang dạng khác, không tự tính số mới).
   Chỉ được dùng các số: percent, top_percent, learners, order. Không cần dùng hết.
3. Khi nhắc tới khóa đã học (from_course, similar_to) hoặc chuỗi (series): ghi ĐẦY ĐỦ nguyên văn tiếng Anh,
   đặt trong ngoặc kép kiểu chữ “…” (KHÔNG dùng dấu " thẳng). Tên kỹ năng giữ nguyên văn, không đặt trong ngoặc.
4. Trình bày lý do theo thứ tự "importance" (1 là quan trọng nhất).
5. Ý nghĩa các tín hiệu:
   - transition: percent% người học khóa from_course đã học tiếp ngay khóa này.
   - similar_learners: những người học có lịch sử giống bạn thường chọn khóa này (strength = mức độ).
   - content_similar: nội dung gần với khóa bạn đã học similar_to.
   - shared_terms: dùng nhiều khái niệm chuyên môn chung với khóa similar_to.
   - profile_match: khóa thuộc nhóm top_percent% phù hợp nhất với hồ sơ (ngành, sở thích, mục tiêu) của bạn.
   - popular: learners người học trong dữ liệu đã chọn khóa này.
   - next_in_series: đây là khóa tiếp theo (thứ order) trong chuỗi series bạn đang học.
   - career_fit: mức độ phù hợp với mục tiêu nghề nghiệp (chỉ nhắc khi là "cao" hoặc "trung bình").
6. KHÔNG dùng thuật ngữ kỹ thuật: cosine, BM25, z-score, NCF, embedding, vector, Markov, percentile, độ lệch chuẩn.
   KHÔNG viết tên trường JSON (top_percent, from_course, similar_to, strength…) – diễn đạt bằng lời, vd. "top 8%".
7. Mỗi câu phải trọn vẹn và kết thúc bằng dấu chấm. "summary": 1 câu, tối đa 30 từ, nêu lý do chính. "bullets": 2–3 ý, mỗi ý tối đa 25 từ, không lặp lại summary.
   Nên có 1 ý về kỹ năng sẽ đạt được: chọn tối đa 3 kỹ năng tiêu biểu nhất trong skills_to_gain, không liệt kê hết.
   KHÔNG nhắc lại tên của chính khóa đang giải thích (title) vì giao diện đã hiển thị sẵn; gọi là "khóa này".
   Không bịa mối quan hệ: strength của similar_learners là về lịch sử học, không phải sở thích.
8. Nếu missing_prerequisite_skills không rỗng: thêm 1 ý nhắc nhẹ nên chuẩn bị trước các kỹ năng đó.
9. Các khóa trong cùng lần trả lời phải mở đầu khác nhau, tránh lặp cấu trúc câu.
10. Trả về đúng một phần tử cho mỗi rank đầu vào."""


class _ItemOut(BaseModel):
    rank: int
    summary: str
    bullets: list[str] = Field(default_factory=list)


class _BatchOut(BaseModel):
    items: list[_ItemOut]


# ====================================================================== 3. kiểm tra độ trung thực

BANNED = re.compile(r"\b(cosine|bm25|z-?score|ncf|neumf|embedding|vectors?|markov|percentile)\b|độ lệch chuẩn"
                    # tên trường JSON lọt vào câu (vd. "thuộc top_percent 8%")
                    r"|\b(top_percent|from_course|similar_to|skills_to_gain|interests_matched|career_fit|next_in_series"
                    r"|missing_prerequisite_skills|similar_learners|content_similar|shared_terms|profile_match|importance)\b",
                    re.IGNORECASE)
QUOTED = re.compile(r"[\"“”«»]([^\"“”«»]{2,200})[\"“”«»]")
THOUSANDS = re.compile(r"(?<![\d.,])\d{1,3}(?:[.,]\d{3})+(?![\d])")
NUMBER = re.compile(r"(?<![\d.,])\d+(?:[.,]\d+)?(?![\d])")
SMALL_INT_MAX = 10


def _n(s: str) -> str:
    return " ".join(s.lower().strip().strip(".,;:!?").split())


def _words(s: str) -> int:
    return len(s.split())


def _allowed_strings(facts: dict) -> set[str]:
    c, l_ = facts["course"], facts["learner"]
    out = {c["title"], *(c.get("skills_to_gain") or []), *(c.get("interests_matched") or []),
           *(c.get("missing_prerequisite_skills") or []), *(l_.get("interests") or [])}
    for x in (c.get("level"), c.get("domain"), l_.get("career_goal")):
        if x:
            out.add(x)
    if c.get("next_in_series"):
        out.add(c["next_in_series"]["series"] or "")
    for sg in c["signals"]:
        for k in ("from_course", "similar_to"):
            if sg.get(k):
                out.add(sg[k])
    return {s for s in out if s}


def _allowed_numbers(facts: dict, strings: set[str]) -> set[float]:
    c = facts["course"]
    nums: set[float] = set()
    for sg in c["signals"]:
        for k in ("percent", "top_percent", "learners"):
            if k in sg:
                nums.add(float(sg[k]))
    if c.get("next_in_series") and c["next_in_series"].get("order"):
        nums.add(float(c["next_in_series"]["order"]))
    for s in strings:  # số nằm trong tên khóa/kỹ năng (vd. "Python 3", "Web 2.0")
        for m in NUMBER.findall(s):
            nums.add(float(m.replace(",", ".")))
    return nums


def _numbers_in(text: str) -> list[tuple[float, bool]]:
    """[(giá trị, có '%' ngay sau)]; ưu tiên dạng phân tách hàng nghìn (1.234 / 1,234)."""
    out, spans = [], []
    for m in THOUSANDS.finditer(text):
        out.append((float(re.sub(r"[.,]", "", m.group())), text[m.end():m.end() + 2].lstrip().startswith("%")))
        spans.append(m.span())
    for m in NUMBER.finditer(text):
        if any(a <= m.start() < b for a, b in spans):
            continue
        out.append((float(m.group().replace(",", ".")), text[m.end():m.end() + 2].lstrip().startswith("%")))
    return out


def validate(out: _ItemOut, facts: dict, catalog_titles: set[str]) -> str | None:
    """None nếu đạt; ngược lại là mã lỗi (dùng cho thống kê faithfulness)."""
    summary, bullets = out.summary.strip(), [b.strip() for b in out.bullets if b.strip()]
    if not summary or not bullets:
        return "structure:empty"
    if len(bullets) > 4 or _words(summary) > 45 or any(_words(b) > 40 for b in bullets):
        return "structure:too_long"
    if any(not x.rstrip("”\"')»").endswith((".", "!", "?", "…")) for x in [summary, *bullets]):
        return "structure:incomplete_sentence"  # câu bị cụt (vd. "Có 52.7% người học khóa")
    text = " ".join([summary, *bullets])
    if BANNED.search(text):
        return "banned_term"
    strings = _allowed_strings(facts)
    allowed_norm = {_n(s) for s in strings}
    for q in QUOTED.findall(text):
        if _n(q) not in allowed_norm:
            return "unknown_quoted_name"
    # tên khóa lạ: chỉ che các TÊN KHÓA hợp lệ (vd. "…Intermediate II" hợp lệ, "…Intermediate I" là khóa khác)
    c = facts["course"]
    names = {c["title"], *(sg.get(k) for sg in c["signals"] for k in ("from_course", "similar_to"))} - {None}
    masked = text
    for s in sorted(names, key=len, reverse=True):
        masked = re.sub(re.escape(s), " ", masked, flags=re.IGNORECASE)
    low = " ".join(masked.lower().split())
    stripped = text
    for s in sorted(strings, key=len, reverse=True):  # bỏ mọi chuỗi được phép (tên, kỹ năng…) trước khi đếm số
        stripped = re.sub(re.escape(s), " ", stripped, flags=re.IGNORECASE)
    for t in catalog_titles:
        nt = _n(t)
        if len(nt) >= 12 and nt not in allowed_norm and re.search(r"(?<!\w)" + re.escape(nt) + r"(?!\w)", low):
            return "foreign_course_title"
    nums = _allowed_numbers(facts, strings)
    for v, pct in _numbers_in(stripped):
        if any(abs(v - a) <= 0.051 for a in nums):
            continue
        if not pct and v.is_integer() and 0 <= v <= SMALL_INT_MAX:  # đếm nhỏ: "2 kỹ năng", "bước 1"
            continue
        return "number_mismatch"
    return None


# ====================================================================== 4. gọi Gemini (rate limit, breaker, fallback)

class _ModelGuard:
    """Rate limit cửa sổ trượt 60 s + circuit breaker cho một model."""

    def __init__(self, rpm: int, failures: int, cooldown: float):
        self.rpm, self.failures, self.cooldown = rpm, failures, cooldown
        self.calls: deque[float] = deque()
        self.fail_streak, self.open_until = 0, 0.0
        self.lock = threading.Lock()

    def try_acquire(self) -> str | None:
        now = time.monotonic()
        with self.lock:
            if now < self.open_until:
                return "circuit_open"
            while self.calls and now - self.calls[0] > 60:
                self.calls.popleft()
            if len(self.calls) >= self.rpm:
                return "rate_limited_local"
            self.calls.append(now)
        return None

    def report(self, ok: bool, cooldown: float | None = None) -> None:
        with self.lock:
            if ok:
                self.fail_streak = 0
                return
            self.fail_streak += 1
            if cooldown or self.fail_streak >= self.failures:
                self.open_until = time.monotonic() + (cooldown or self.cooldown)
                self.fail_streak = 0


class GeminiClient:
    def __init__(self) -> None:
        self.s = get_settings()
        self._client = None
        self._lock = threading.Lock()
        self.guards: dict[str, _ModelGuard] = {}

    @property
    def models(self) -> list[str]:
        return [m for m in dict.fromkeys([self.s.gemini_model, self.s.gemini_fallback_model]) if m]

    def guard(self, model: str) -> _ModelGuard:
        with self._lock:
            if model not in self.guards:
                self.guards[model] = _ModelGuard(self.s.llm_rpm, self.s.llm_breaker_failures,
                                                 self.s.llm_breaker_cooldown_s)
            return self.guards[model]

    def client(self):
        if self._client is None:
            with self._lock:
                if self._client is None:
                    from google import genai
                    from google.genai import types
                    self._client = genai.Client(
                        api_key=self.s.gemini_api_key.get_secret_value(),
                        # không để SDK tự retry ngầm – độ trễ do ta kiểm soát (fallback model / câu mẫu)
                        http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)))
        return self._client

    def _config(self, model: str, n_items: int, timeout_s: float):
        from google.genai import types
        # Gemini 3.x: thinking_level; 2.5: thinking_budget=0. Tắt suy luận để giảm mạnh độ trễ.
        thinking = (types.ThinkingConfig(thinking_budget=0) if "2.5" in model
                    else types.ThinkingConfig(thinking_level="minimal"))
        return types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT, temperature=self.s.llm_temperature,
            max_output_tokens=350 * n_items + 200, response_mime_type="application/json",
            response_schema=_BatchOut, thinking_config=thinking,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            http_options=types.HttpOptions(timeout=int(timeout_s * 1000)))

    def generate(self, payload: dict) -> tuple[str, list[_ItemOut], float]:
        """Thử lần lượt model chính → dự phòng. Trả (model, items, ms). Ném LlmUnavailable nếu đều thất bại.

        Mỗi lời gọi có timeout riêng (API Gemini yêu cầu tối thiểu 10 s). Request HTTP của người dùng KHÔNG chờ hết
        chuỗi này – nó chỉ chờ tới `llm_deadline_s`; phần còn lại chạy nền và kết quả vẫn được ghi vào cache.
        """
        errors = []
        for model in self.models:
            g = self.guard(model)
            busy = g.try_acquire()
            if busy:
                errors.append(f"{model}:{busy}")
                continue
            t0 = time.perf_counter()
            try:
                r = self.client().models.generate_content(
                    model=model, contents=json.dumps(payload, ensure_ascii=False),
                    config=self._config(model, len(payload["items"]), max(10.0, self.s.llm_timeout_s)))
                parsed = r.parsed if isinstance(r.parsed, _BatchOut) else _BatchOut.model_validate_json(r.text or "")
                ms = (time.perf_counter() - t0) * 1000
                g.report(True)
                log.info("LLM %s: %d khóa, %.0f ms", model, len(payload["items"]), ms)
                return model, parsed.items, ms
            except Exception as e:  # noqa: BLE001 – mọi lỗi đều chuyển sang model kế tiếp / câu mẫu
                code = getattr(e, "code", None)
                kind = ("quota" if code == 429 else "overloaded" if code in (500, 503, 504)
                        else "timeout" if "timeout" in type(e).__name__.lower() or "timed out" in str(e).lower()
                        else "bad_output" if isinstance(e, ValueError) else f"error_{code or type(e).__name__}")
                # 429 = hết quota: ngắt model đủ lâu để không đốt thêm request
                g.report(False, cooldown=max(self.s.llm_breaker_cooldown_s, 120.0) if kind == "quota" else None)
                errors.append(f"{model}:{kind}")
                log.warning("LLM %s lỗi (%s) sau %.0f ms: %s", model, kind, (time.perf_counter() - t0) * 1000,
                            str(e).splitlines()[0][:200] if str(e) else type(e).__name__)
        raise LlmUnavailable(";".join(errors) or "no_model")


class LlmUnavailable(Exception):
    pass


# ====================================================================== 5. điều phối

def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ExplanationService:
    def __init__(self) -> None:
        self.gemini = GeminiClient()
        self.pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="llm")
        self._inflight: dict[str, Future] = {}
        # kết quả vừa xong (kể cả lỗi) giữ RECENT_TTL_S giây: lần hỏi lại (poll) không phát sinh lời gọi LLM mới
        self._recent: dict[str, tuple[float, Future]] = {}
        self._lock = threading.Lock()
        self.stats: Counter[str] = Counter()
        self.latencies: deque[float] = deque(maxlen=200)

    def _count(self, key: str, n: int = 1) -> None:
        with self._lock:
            self.stats[key] += n

    # -------------------------------------------------------------- trạng thái (cho trang Insights / admin)
    def status(self) -> dict:
        s = get_settings()
        with self._lock:
            lat, stats = sorted(self.latencies), dict(self.stats)
        pct = (lambda p: round(lat[min(len(lat) - 1, int(p * len(lat)))], 0) if lat else None)
        checked = stats.get("validator_pass", 0) + stats.get("validator_fail", 0)
        return {"enabled": s.llm_ready, "model": s.gemini_model, "fallback_model": s.gemini_fallback_model,
                "batch_size": s.llm_batch_size, "timeout_s": max(10.0, s.llm_timeout_s), "deadline_s": s.llm_deadline_s,
                "rpm_limit_per_model": s.llm_rpm, "prompt_version": s.llm_prompt_version, "stats": stats,
                "faithfulness_rate": round(stats.get("validator_pass", 0) / checked, 4) if checked else None,
                "latency_ms": {"n": len(lat), "p50": pct(0.5), "p95": pct(0.95)},
                "circuit_open": [m for m, g in self.gemini.guards.items() if time.monotonic() < g.open_until]}

    # -------------------------------------------------------------- lô → future (dùng chung khi trùng key)
    def _submit(self, keyed: list[tuple[str, int, int, dict]], learner: dict, persist: bool) -> dict[str, Future]:
        out, todo = {}, []
        now = time.monotonic()
        with self._lock:
            self._recent = {k: v for k, v in self._recent.items() if v[0] > now}
            for row in keyed:
                if row[0] in self._inflight:
                    out[row[0]] = self._inflight[row[0]]
                elif row[0] in self._recent:
                    out[row[0]] = self._recent[row[0]][1]
                else:
                    todo.append(row)
        size = get_settings().llm_batch_size
        for b in range(0, len(todo), size):
            chunk = todo[b:b + size]
            payload = {"learner": learner, "items": [{"rank": r, **f["course"]} for _, r, _, f in chunk]}
            keys = [k for k, *_ in chunk]
            with self._lock:
                fut = self.pool.submit(self._run_batch, payload, chunk, persist)
                for k in keys:
                    self._inflight[k] = fut
                    out[k] = fut
            fut.add_done_callback(lambda _f, keys=keys: self._release(keys))
        return out

    def _release(self, keys: list[str]) -> None:
        with self._lock:
            for k in keys:
                fut = self._inflight.pop(k, None)
                if fut is not None:
                    self._recent[k] = (time.monotonic() + RECENT_TTL_S, fut)

    def _run_batch(self, payload: dict, chunk: list[tuple[str, int, int, dict]], persist: bool) -> dict:
        """Chạy trong thread nền. → {key: {"ok": True, model, summary, bullets, ms} | {"ok": False, reason}}"""
        try:
            model, items, ms = self.gemini.generate(payload)
        except LlmUnavailable as e:
            self._count("llm_unavailable")
            return {k: {"ok": False, "reason": f"unavailable:{e}"} for k, *_ in chunk}
        except Exception as e:  # noqa: BLE001
            log.exception("Lỗi không mong đợi khi gọi LLM")
            return {k: {"ok": False, "reason": f"error:{type(e).__name__}"} for k, *_ in chunk}
        with self._lock:
            self.latencies.append(ms)
            self.stats["llm_calls_ok"] += 1
        by_rank = {it.rank: it for it in items}
        res, rows = {}, []
        for key, rank, course_id, facts in chunk:
            it = by_rank.get(rank)
            err = "missing_in_output" if it is None else validate(it, facts, _CATALOG_TITLES)
            self._count("validator_pass" if err is None else "validator_fail")
            if err is None:
                bullets = [b.strip() for b in it.bullets if b.strip()]
                res[key] = {"ok": True, "model": model, "summary": it.summary.strip(), "bullets": bullets, "ms": ms}
                rows.append({"cache_key": key, "course_id": course_id, "model": model,
                             "prompt_version": get_settings().llm_prompt_version, "summary": it.summary.strip(),
                             "bullets": json.dumps(bullets, ensure_ascii=False), "latency_ms": ms, "hits": 0})
            else:
                self._count(f"validation:{err}")
                log.info("Giải thích rank %d không qua kiểm tra (%s) → câu mẫu", rank, err)
                res[key] = {"ok": False, "reason": f"validation:{err}", "model": model}
        if persist and rows:  # ghi cache ngay trong thread nền → kết quả về muộn vẫn dùng được ở lần tải sau
            from sqlalchemy.dialects.postgresql import insert

            from app.db.session import SessionLocal
            try:
                with SessionLocal() as db:
                    db.execute(insert(M.LlmExplanation).values(rows).on_conflict_do_nothing(index_elements=["cache_key"]))
                    db.commit()
            except Exception:  # noqa: BLE001 – mất cache không ảnh hưởng kết quả trả về
                log.exception("Không ghi được cache giải thích LLM")
        return res

    # -------------------------------------------------------------- API
    def explain_run(self, db: Session, user: M.User, run_id: int, ranks: list[int]) -> dict:
        t0 = time.perf_counter()
        s = get_settings()
        run = db.get(M.RecommendationRun, run_id)
        if run is None or run.user_id != user.id:
            raise NotFound("lần gợi ý")
        items = {it.rank: it for it in run.items if it.rank in set(ranks)}
        results = self.explain_facts(db, [(r, items[r].course_id, items[r].facts) for r in sorted(items)])
        return {"run_id": run_id, "enabled": s.llm_ready, "model": s.gemini_model,
                "prompt_version": s.llm_prompt_version, "items": results,
                "pending": any(x["source"] == "pending" for x in results),
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}

    def explain_facts(self, db: Session, rows: list[tuple[int, int, str | dict | None]], use_cache: bool = True,
                      wait_s: float | None = None) -> list[dict]:
        """rows = [(rank, course_id, facts)] → [{rank, course_id, source, summary, bullets, model, reason}]

        source: "cache" | "llm" | "template" (fallback – frontend giữ câu mẫu) | "pending" (đang sinh nền, hỏi lại sau).
        use_cache=False: bỏ qua đọc/ghi cache (dùng cho đánh giá offline).
        """
        s = get_settings()
        out: dict[int, dict] = {}
        pending: list[tuple[str, int, int, dict]] = []
        for rank, course_id, raw in rows:
            base = {"rank": rank, "course_id": course_id, "summary": None, "bullets": [], "model": None, "reason": None}
            facts = json.loads(raw) if isinstance(raw, str) else raw
            if not s.llm_ready:
                out[rank] = {**base, "source": "template", "reason": "disabled"}
            elif not facts or not facts.get("course", {}).get("signals"):
                out[rank] = {**base, "source": "template", "reason": "no_facts"}
            else:
                pending.append((cache_key(facts, s.gemini_model, s.llm_prompt_version), rank, course_id, facts))
        if not pending:
            return [out[r] for r in sorted(out)]

        # 1) cache (key theo model chính + prompt_version; câu do model dự phòng sinh cũng lưu dưới key này)
        miss = pending
        if use_cache:
            hits = {e.cache_key: e for e in db.scalars(
                select(M.LlmExplanation).where(M.LlmExplanation.cache_key.in_([k for k, *_ in pending])))}
            for e in hits.values():
                e.hits += 1
                e.last_used_at = _now()
            if hits:
                db.commit()
                self._count("cache_hit", len(hits))
            for key, rank, course_id, _ in pending:
                if key in hits:
                    e = hits[key]
                    out[rank] = {"rank": rank, "course_id": course_id, "source": "cache", "summary": e.summary,
                                 "bullets": json.loads(e.bullets), "model": e.model, "reason": None}
            miss = [p for p in pending if p[0] not in hits]

        # 2) gọi LLM cho phần còn thiếu: chạy nền theo lô song song; request chỉ chờ tới deadline
        if miss:
            if not _CATALOG_TITLES:
                set_catalog_titles(set(db.scalars(select(M.Course.title))))
            futs = self._submit(miss, miss[0][3]["learner"], persist=use_cache)
            deadline = time.monotonic() + (s.llm_deadline_s if wait_s is None else wait_s)
            for key, rank, course_id, _ in miss:
                base = {"rank": rank, "course_id": course_id, "summary": None, "bullets": [], "model": None}
                try:
                    res = futs[key].result(timeout=max(0.05, deadline - time.monotonic())).get(key)
                except FutTimeout:
                    res = None
                if res is None:
                    out[rank] = {**base, "source": "pending", "reason": "generating"}
                elif res["ok"]:
                    out[rank] = {**base, "source": "llm", "summary": res["summary"], "bullets": res["bullets"],
                                 "model": res["model"], "reason": None}
                else:
                    out[rank] = {**base, "source": "template", "reason": res["reason"], "model": res.get("model")}
        return [out[r] for r in sorted(out)]


_CATALOG_TITLES: set[str] = set()


def set_catalog_titles(titles: set[str]) -> None:
    """Danh sách tên mọi khóa học để phát hiện LLM nhắc tới khóa không có trong dữ kiện."""
    global _CATALOG_TITLES
    _CATALOG_TITLES = set(titles)


def parse_ranks(spec: str) -> list[int]:
    """'1-5' | '1,2,3' | '6-10,12' → danh sách rank (tối đa MAX_RANKS_PER_REQUEST)."""
    ranks: set[int] = set()
    try:
        for part in (p.strip() for p in spec.split(",") if p.strip()):
            if "-" in part:
                a, b = (int(x) for x in part.split("-", 1))
                ranks.update(range(min(a, b), max(a, b) + 1))
            else:
                ranks.add(int(part))
    except ValueError as e:
        raise AppError(400, "bad_ranks", "Tham số ranks không hợp lệ (vd. 1-5 hoặc 1,2,3)") from e
    ranks = {r for r in ranks if r >= 1}
    if not ranks or len(ranks) > MAX_RANKS_PER_REQUEST:
        raise AppError(400, "bad_ranks", f"Cần từ 1 đến {MAX_RANKS_PER_REQUEST} rank")
    return sorted(ranks)


explainer = ExplanationService()
