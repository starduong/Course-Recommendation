"""Thiết lập & kiểm tra kịch bản "gợi ý lại khóa học cuối cùng đã học" cho 3 người học thật.

    python -m scripts.manual_rec_test select              # chỉ in 3 tài khoản được chọn (không ghi gì)
    python -m scripts.manual_rec_test apply               # backup -> đổi 3 lượt học sang not_learned -> ghi .env
    python -m scripts.manual_rec_test report [--md FILE]  # chạy gợi ý cho 3 tài khoản trong .env, in kết quả
    python -m scripts.manual_rec_test rollback --backup backups/manual_rec_test_<ts>.json

Quy tắc chọn (xác định, KHÔNG dựa vào kết quả gợi ý):
- Người học của bộ dữ liệu, tài khoản đang hoạt động, hồ sơ có đủ 3 trường (ngành, sở thích, mục tiêu nghề nghiệp).
- Toàn bộ lịch sử "đã học" là dữ liệu gốc (source = dataset) – không có lượt học thêm trên web.
- Không thuộc danh sách tài khoản demo (/api/auth/demo-accounts) để không đụng tới dữ liệu mà test tự động dùng.
- "Khóa học cuối cùng" = lượt học có interaction_date lớn nhất; chỉ nhận người có DUY NHẤT một khóa ở ngày đó
  (tránh mơ hồ khi nhiều khóa cùng ngày). Lượt học đó phải đang ở trạng thái completed ("đã học").
- Đa dạng: 3 nhóm độ dài lịch sử (ngắn 3–4, trung bình 6–8, dài ≥ 10 khóa đã học), khóa cuối thuộc 3 lĩnh vực khác
  nhau. Trong mỗi nhóm lấy người có dataset_user_id nhỏ nhất thỏa điều kiện.

An toàn dữ liệu: `apply` ghi file backup JSON (trạng thái gốc + updated_at của đúng 3 bản ghi) trước khi sửa,
chỉ UPDATE cột status của đúng 3 bản ghi theo khóa chính, không xóa gì. `rollback` khôi phục từ file backup.
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import func, select, true  # noqa: E402

from app.api.routes.auth import demo_accounts  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db import models as M  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services import manual_test_service  # noqa: E402
from recsys.engine import split_list  # noqa: E402

log = logging.getLogger("manual_rec_test")
ENV_FILE = ROOT / ".env"
BACKUP_DIR = ROOT / "backups"
BUCKETS = (("short", 3, 4), ("medium", 6, 8), ("long", 10, 10_000))
BEGIN, END = "# >>> MANUAL RECOMMENDATION TESTING (scripts/manual_rec_test.py)", "# <<< MANUAL RECOMMENDATION TESTING"


def select_cases(db) -> list[dict]:
    demo_ids = {a["user_id"] for a in demo_accounts(db)["accounts"]}
    users = db.execute(select(M.User.id, M.User.dataset_user_id, M.User.email)
                       .join(M.LearnerProfile, M.LearnerProfile.user_id == M.User.id)
                       .where(M.User.is_dataset_user == true(), M.User.is_active == true(),
                              M.LearnerProfile.field_of_study.is_not(None), M.LearnerProfile.interests.is_not(None),
                              M.LearnerProfile.career_goal.is_not(None))
                       .order_by(M.User.dataset_user_id)).all()
    learned, has_web = {}, set()
    for uid, iid, cid, d, st, src in db.execute(select(M.Interaction.user_id, M.Interaction.id, M.Interaction.course_id,
                                                       M.Interaction.interaction_date, M.Interaction.status,
                                                       M.Interaction.source)
                                                .where(M.Interaction.status.in_(M.LEARNED_STATUSES))):
        learned.setdefault(uid, []).append((d, cid, iid, st))
        if src != "dataset":
            has_web.add(uid)
    courses = {c.id: c for c in db.scalars(select(M.Course))}
    chosen, used_domains = [], set()
    for name, lo, hi in BUCKETS:
        for uid, duid, email in users:
            if uid in demo_ids or uid in has_web or any(c["user_id"] == uid for c in chosen):
                continue
            h = learned.get(uid, [])
            if not lo <= len(h) <= hi:
                continue
            last_date = max(d for d, *_ in h)
            last = [x for x in h if x[0] == last_date]
            if len(last) != 1 or last[0][3] != "completed":
                continue
            c = courses[last[0][1]]
            dom = (split_list(c.domain) or ["(none)"])[0]
            if not c.is_active or dom in used_domains:
                continue
            used_domains.add(dom)
            chosen.append({"bucket": name, "user_id": uid, "dataset_user_id": duid, "email": email,
                           "n_learned": len(h), "interaction_id": last[0][2], "course_id": c.id,
                           "course_key": c.course_key, "course_title": c.title, "course_domain": dom,
                           "last_date": last_date.isoformat()})
            break
    if len(chosen) != 3:
        raise SystemExit(f"Chỉ chọn được {len(chosen)} tài khoản phù hợp")
    return chosen


def write_env(cases: list[dict], enabled: bool = True) -> None:
    """Thêm / thay thế đúng khối MANUAL RECOMMENDATION TESTING trong .env; giữ nguyên mọi biến khác."""
    raw = ENV_FILE.read_bytes().decode("utf-8") if ENV_FILE.exists() else ""
    nl = "\r\n" if "\r\n" in raw else "\n"  # giữ nguyên kiểu xuống dòng của file .env
    text = raw.replace("\r\n", "\n")
    lines = [BEGIN,
             "# Purpose: verify whether the last previously learned course can appear again in recommendations.",
             "# Values are users.id / courses.id taken from CourseRecDB (see docs/RECOMMENDATION_MANUAL_TEST.md).",
             "# No password / secret here. Rollback: python -m scripts.manual_rec_test rollback --backup <file>",
             f"RECOMMENDATION_TEST_ENABLED={'true' if enabled else 'false'}",
             "RECOMMENDATION_TEST_TOP_N=10", ""]
    for n, c in enumerate(cases, 1):
        lines += [f"# Test User {n}: {c['email']} | last course: {c['course_key']} – {c['course_title']}",
                  f"TEST_USER_{n}_ID={c['user_id']}", f"TEST_USER_{n}_COURSE_ID={c['course_id']}", ""]
    lines.append(END)
    block = "\n".join(lines)
    pat = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.S)
    if pat.search(text):
        text = pat.sub(lambda _m: block, text)
    else:
        # bỏ các dòng gán trùng khóa (vd. copy từ .env.example) để không có hai giá trị cho cùng một biến
        keys = re.compile(r"^(RECOMMENDATION_TEST_ENABLED|RECOMMENDATION_TEST_TOP_N|TEST_USER_[123]_(ID|COURSE_ID))=")
        text = "\n".join(x for x in text.split("\n") if not keys.match(x.strip()))
        text = text.rstrip("\n") + "\n\n" + block + "\n"
    ENV_FILE.write_bytes(text.replace("\n", nl).encode("utf-8"))
    log.info("Đã cập nhật khối kiểm thử trong %s", ENV_FILE)


def cmd_select(_a) -> None:
    with SessionLocal() as db:
        print(json.dumps(select_cases(db), ensure_ascii=False, indent=2))


def cmd_apply(a) -> None:
    with SessionLocal() as db:
        cases = select_cases(db)
        rows = [db.get(M.Interaction, c["interaction_id"]) for c in cases]
        if any(r.status == M.NOT_LEARNED for r in rows) and not a.force:
            raise SystemExit("Đã có bản ghi ở trạng thái not_learned – dùng rollback trước hoặc --force")
        BACKUP_DIR.mkdir(exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = {"created_at": datetime.now().isoformat(timespec="seconds"), "database": get_settings().db_name,
                  "note": "Trạng thái gốc của đúng 3 bản ghi interactions trước khi chuyển sang not_learned",
                  "records": [{**c, "original_status": r.status, "original_updated_at": r.updated_at.isoformat(),
                               "rating": r.rating, "source": r.source, "dataset_split": r.dataset_split}
                              for c, r in zip(cases, rows)]}
        path = BACKUP_DIR / f"manual_rec_test_{ts}.json"
        path.write_text(json.dumps(backup, ensure_ascii=False, indent=2), encoding="utf-8")
        log.info("Backup: %s", path)
        before = Counter(db.execute(select(M.Interaction.status, func.count()).group_by(M.Interaction.status)).all())
        for r in rows:
            r.status = M.NOT_LEARNED
        db.commit()
        after = dict(db.execute(select(M.Interaction.status, func.count()).group_by(M.Interaction.status)).all())
        log.info("Số lượt theo trạng thái trước: %s | sau: %s", dict(before), after)
        write_env(cases)
        print(json.dumps({"backup": str(path), "cases": cases}, ensure_ascii=False, indent=2))


def cmd_rollback(a) -> None:
    data = json.loads(Path(a.backup).read_text(encoding="utf-8"))
    with SessionLocal() as db:
        for rec in data["records"]:
            r = db.get(M.Interaction, rec["interaction_id"])
            if r is None or r.user_id != rec["user_id"] or r.course_id != rec["course_id"]:
                raise SystemExit(f"Bản ghi {rec['interaction_id']} không khớp backup – dừng, không sửa gì")
        for rec in data["records"]:
            r = db.get(M.Interaction, rec["interaction_id"])
            r.status = rec["original_status"]
        db.flush()
        for rec in data["records"]:  # trả updated_at về giá trị gốc
            db.query(M.Interaction).filter(M.Interaction.id == rec["interaction_id"]).update(
                {M.Interaction.updated_at: datetime.fromisoformat(rec["original_updated_at"])},
                synchronize_session=False)
        db.commit()
    if a.disable_env:
        raw = ENV_FILE.read_bytes()
        ENV_FILE.write_bytes(raw.replace(b"RECOMMENDATION_TEST_ENABLED=true", b"RECOMMENDATION_TEST_ENABLED=false"))
    log.info("Đã khôi phục %d bản ghi từ %s", len(data["records"]), a.backup)


def cmd_report(a) -> None:
    with SessionLocal() as db:
        rep = manual_test_service.report(db)
    if not rep["enabled"]:
        raise SystemExit("RECOMMENDATION_TEST_ENABLED=false hoặc chưa cấu hình TEST_USER_n_* trong .env")
    out = json.dumps(rep, ensure_ascii=False, indent=2, default=str)
    if a.json:
        Path(a.json).write_text(out, encoding="utf-8")
        log.info("Đã ghi %s", a.json)
    for c in rep["cases"]:
        print(f"Case {c['case']}: user {c['user_id']} ({c['email']}) | course {c['course_id']} {c['course_title']!r} | "
              f"status={c['interaction']['status'] if c['interaction'] else None} | learned={c['treated_as_learned']} | "
              f"in Top-{c['top_n']}={c['in_top_n']} | rank={c['rank']} | before rerank={c['position_before_rerank']} | "
              f"filtered={c['filtered_reason']}")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("select").set_defaults(f=cmd_select)
    p = sub.add_parser("apply")
    p.add_argument("--force", action="store_true")
    p.set_defaults(f=cmd_apply)
    p = sub.add_parser("report")
    p.add_argument("--json", help="ghi kết quả đầy đủ ra file JSON")
    p.set_defaults(f=cmd_report)
    p = sub.add_parser("rollback")
    p.add_argument("--backup", required=True)
    p.add_argument("--disable-env", action="store_true", help="đặt RECOMMENDATION_TEST_ENABLED=false sau khi khôi phục")
    p.set_defaults(f=cmd_rollback)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
