"""Vận hành & đánh giá tầng giải thích LLM (docs/LLM_EXPLANATION_PLAN.md).

    python -m scripts.llm_explanations status                       # cấu hình + số dòng cache
    python -m scripts.llm_explanations warm [--users 1068,10246] [--k 20]
        # làm nóng cache cho tài khoản demo + 3 tài khoản test trong .env (mặc định) → lúc bảo vệ không phụ thuộc mạng
    python -m scripts.llm_explanations eval [--n 20] [--k 10] [--md ../docs/LLM_EXPLANATION_EVAL.md]
        # đánh giá offline (KHÔNG đọc/ghi cache): faithfulness, lý do bị loại, độ trễ p50/p95, ví dụ so sánh
    python -m scripts.llm_explanations purge --days 30              # xóa cache không dùng quá N ngày

Không tạo recommendation_runs (recommend với persist=False); `warm` chỉ ghi bảng cache. Giống luồng web, người học chưa có
vector hồ sơ sẽ được mã hóa và lưu vector (learner_profiles) ở lần đầu.
Lời gọi được giãn cách theo LLM_RPM để không vượt quota gói miễn phí.
"""
from __future__ import annotations

import argparse
import json
import logging
import statistics
import sys
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import delete, func, select  # noqa: E402

from app.api.routes.auth import demo_accounts  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db import models as M  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services import profile_service, recommendation_service  # noqa: E402
from app.services.llm_explainer import build_facts, explainer  # noqa: E402

log = logging.getLogger("llm_explanations")


def _rows(db, user: M.User, k: int):
    """[(rank, course_id, facts)] giống hệt luồng GET /recommendations (cùng preset mặc định) + câu mẫu."""
    res = recommendation_service.recommend(db, user, k=k, persist=False)
    ctx = profile_service.build_context(db, user)
    rows, templates = [], {}
    for it in res["items"]:
        c = db.get(M.Course, it["course"]["id"])
        rows.append((it["rank"], c.id, build_facts(it, c, ctx.career_goal, ctx.interests)))
        templates[it["rank"]] = {"title": c.title, "reasons": [r["text"] for r in it["reasons"]]}
    return rows, templates


def _pace(n_batches: int) -> None:
    time.sleep(n_batches * 60.0 / get_settings().llm_rpm * 1.05)


def _require_llm() -> None:
    if not get_settings().llm_ready:
        log.error("LLM chưa bật: cần GEMINI_API_KEY và LLM_EXPLAIN_ENABLED=true trong backend/.env")
        sys.exit(2)


def cmd_status() -> None:
    with SessionLocal() as db:
        n = db.scalar(select(func.count()).select_from(M.LlmExplanation))
        by_model = dict(db.execute(select(M.LlmExplanation.model, func.count()).group_by(M.LlmExplanation.model)).all())
    print(json.dumps({**explainer.status(), "cache_rows": n, "cache_by_model": by_model}, indent=2, ensure_ascii=False))


def cmd_warm(users: list[int] | None, k: int) -> None:
    _require_llm()
    s = get_settings()
    with SessionLocal() as db:
        if not users:
            users = [a["user_id"] for a in demo_accounts(db)["accounts"]] + [u for _, u, _ in s.manual_test_cases]
        users = list(dict.fromkeys(users))
        log.info("Làm nóng cache cho %d tài khoản, Top-%d", len(users), k)
        total = Counter()
        for uid in users:
            u = db.get(M.User, uid)
            if u is None:
                log.warning("Bỏ qua user %s (không tồn tại)", uid)
                continue
            rows, _ = _rows(db, u, k)
            t0 = time.perf_counter()
            out = explainer.explain_facts(db, rows, use_cache=True, wait_s=90)
            c = Counter(x["source"] for x in out)
            total.update(c)
            log.info("user %s: %s (%.1f s)", uid, dict(c), time.perf_counter() - t0)
            if c.get("llm"):
                _pace(-(-c["llm"] // s.llm_batch_size))
        log.info("Tổng: %s", dict(total))


def cmd_eval(n: int, k: int, md: Path | None) -> None:
    _require_llm()
    s = get_settings()
    with SessionLocal() as db:
        # mẫu xác định: người học của bộ dữ liệu có đủ 3 trường hồ sơ, lấy cách đều theo id
        ids = list(db.scalars(select(M.User.id).join(M.LearnerProfile).where(
            M.User.is_dataset_user, M.User.is_active, M.LearnerProfile.career_goal.is_not(None),
            M.LearnerProfile.interests.is_not(None)).order_by(M.User.id)))
        step = max(1, len(ids) // n)
        sample = ids[::step][:n]
        log.info("Đánh giá %d người học × Top-%d (model %s, prompt %s)", len(sample), k, s.gemini_model, s.llm_prompt_version)
        before = Counter(explainer.stats)
        lat0 = len(explainer.latencies)
        sources, reasons, examples, req_s = Counter(), Counter(), [], []
        for i, uid in enumerate(sample, 1):
            rows, tpl = _rows(db, db.get(M.User, uid), k)
            t0 = time.perf_counter()
            out = explainer.explain_facts(db, rows, use_cache=False, wait_s=90)
            req_s.append(time.perf_counter() - t0)
            for x in out:
                sources[x["source"]] += 1
                if x["reason"]:
                    reasons[x["reason"]] += 1
                if x["source"] == "llm" and len(examples) < 6 and x["rank"] in (1, 4, 7):
                    examples.append({"user": i, "rank": x["rank"], **tpl[x["rank"]], "summary": x["summary"],
                                     "bullets": x["bullets"], "model": x["model"]})
            log.info("[%d/%d] %s – %.1f s", i, len(sample), dict(Counter(x["source"] for x in out)), req_s[-1])
            _pace(-(-len(rows) // s.llm_batch_size))
        st = Counter(explainer.stats)
        st.subtract(before)
        lat = sorted(list(explainer.latencies)[lat0:]) if len(explainer.latencies) > lat0 else sorted(explainer.latencies)
        checked = st["validator_pass"] + st["validator_fail"]
        report = {
            "date": datetime.now().isoformat(timespec="seconds"), "model": s.gemini_model,
            "fallback_model": s.gemini_fallback_model, "prompt_version": s.llm_prompt_version,
            "batch_size": s.llm_batch_size, "n_users": len(sample), "k": k, "n_items": sum(sources.values()),
            "sources": dict(sources),
            "faithfulness_rate": round(st["validator_pass"] / checked, 4) if checked else None,
            "validator_checked": checked,
            "rejections": {kk.removeprefix("validation:"): v for kk, v in st.items() if kk.startswith("validation:") and v},
            "fallback_reasons": dict(reasons),
            "llm_call_latency_ms": {"n": len(lat), "p50": _pct(lat, .5), "p95": _pct(lat, .95),
                                    "mean": round(statistics.mean(lat)) if lat else None},
            "request_latency_s": {"p50": round(_pct(sorted(req_s), .5) or 0, 2), "p95": round(_pct(sorted(req_s), .95) or 0, 2)},
            "examples": examples,
        }
    out_json = ROOT / "logs" / f"llm_eval_{datetime.now():%Y%m%d_%H%M%S}.json"
    out_json.parent.mkdir(exist_ok=True)
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Đã ghi %s", out_json)
    print(json.dumps({k_: v for k_, v in report.items() if k_ != "examples"}, indent=2, ensure_ascii=False))
    if md:
        md.write_text(_markdown(report), encoding="utf-8")
        log.info("Đã ghi %s", md)


def _pct(a: list[float], p: float):
    return round(a[min(len(a) - 1, int(p * len(a)))], 1) if a else None


def _markdown(r: dict) -> str:
    L = [f"# Đánh giá tầng giải thích LLM ({r['date'][:10]})", "",
         "Sinh bởi `python -m scripts.llm_explanations eval` – không dùng cache, mỗi khóa đi qua bộ kiểm tra độ trung thực.", "",
         "| Chỉ số | Giá trị |", "|---|---|",
         f"| Model (dự phòng) | `{r['model']}` (`{r['fallback_model']}`) |",
         f"| Prompt version · batch size | {r['prompt_version']} · {r['batch_size']} |",
         f"| Mẫu | {r['n_users']} người học × Top-{r['k']} = {r['n_items']} khóa |",
         f"| **Faithfulness rate** (qua kiểm tra / số câu LLM được kiểm tra) | **{_fmt_pct(r['faithfulness_rate'])}** ({r['validator_checked']} câu) |",
         f"| Nguồn hiển thị cuối | {', '.join(f'{k}: {v}' for k, v in r['sources'].items())} |",
         f"| Độ trễ một lời gọi LLM p50 / p95 | {r['llm_call_latency_ms']['p50']} / {r['llm_call_latency_ms']['p95']} ms (n = {r['llm_call_latency_ms']['n']}) |",
         f"| Độ trễ cả request (các lô song song) p50 / p95 | {r['request_latency_s']['p50']} / {r['request_latency_s']['p95']} s |",
         "", "## Lý do bị loại (validator)", ""]
    L += [f"- `{k}`: {v}" for k, v in r["rejections"].items()] or ["- (không có)"]
    L += ["", "## Lý do dùng câu mẫu (fallback)", ""]
    L += [f"- `{k}`: {v}" for k, v in r["fallback_reasons"].items()] or ["- (không có)"]
    L += ["", "## Ví dụ: câu mẫu và LLM", ""]
    for e in r["examples"]:
        L += [f"### Người học {e['user']} · #{e['rank']} {e['title']}", "", "**Câu mẫu**", ""]
        L += [f"- {t}" for t in e["reasons"]]
        L += ["", f"**LLM** (`{e['model']}`)", "", f"> {e['summary']}", ">"]
        L += [f"> - {b}" for b in e["bullets"]]
        L.append("")
    return "\n".join(L) + "\n"


def _fmt_pct(x):
    return "—" if x is None else f"{x * 100:.1f}%"


def cmd_purge(days: int) -> None:
    with SessionLocal() as db:
        cut = datetime.utcnow() - timedelta(days=days)
        n = db.execute(delete(M.LlmExplanation).where(M.LlmExplanation.last_used_at < cut)).rowcount
        db.commit()
    log.info("Đã xóa %d dòng cache không dùng từ %s", n, cut.date())


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    w = sub.add_parser("warm")
    w.add_argument("--users", type=lambda x: [int(v) for v in x.split(",") if v.strip()])
    w.add_argument("--k", type=int, default=20)
    e = sub.add_parser("eval")
    e.add_argument("--n", type=int, default=20)
    e.add_argument("--k", type=int, default=10)
    e.add_argument("--md", type=Path)
    pg = sub.add_parser("purge")
    pg.add_argument("--days", type=int, default=30)
    a = ap.parse_args()
    if a.cmd == "status":
        cmd_status()
    elif a.cmd == "warm":
        cmd_warm(a.users, a.k)
    elif a.cmd == "eval":
        cmd_eval(a.n, a.k, a.md)
    else:
        cmd_purge(a.days)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for noisy in ("httpx", "httpx2", "google_genai", "sentence_transformers"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    main()
