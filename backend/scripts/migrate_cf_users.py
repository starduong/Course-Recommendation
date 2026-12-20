"""Nạp ĐỦ người học và lượt học thật của data_cf_4114 (catalog 4.114 khóa) vào DB.

    python -m scripts.migrate_cf_users dry-run     # đếm + kiểm tra, không ghi
    python -m scripts.migrate_cf_users apply       # thêm người học mới, hồ sơ trống, lượt học (một giao dịch)
    python -m scripts.migrate_cf_users rollback    # xóa đúng những người học script đã thêm (CASCADE xóa lượt học)

Bối cảnh: DB đang có 20.544 người học của bộ đánh giá (data_Final_can_bang, 278 khóa) + 21.413 lượt 'cf' của chính họ
trên các khóa ngoài 278 (scripts.migrate_cf_history). data_cf_4114 (baseline/tao_du_lieu_cf_4114.py) có 78.510 người
học thật trên đủ 4.114 khóa: review Coursera trong data/coursera/raw/reviews.jsonl, giữ người có ≥ 3 khóa, + 6.307
người Udemy của bộ cũ. Script thêm phần còn thiếu:

- Người học: mọi userId của data_cf_4114 chưa có trong DB → users (email learner<id>@dataset.local, mật khẩu demo,
  is_dataset_user) như scripts.import_data.
- Hồ sơ: learner_profiles TRỐNG (ngành / mục tiêu nghề / sở thích = NULL). Dữ liệu review không có các thông tin này;
  hệ thống xử lý như người "chỉ có lịch sử học" (Markov + nội dung khóa đã học). Không tạo chunk hồ sơ.
- Lượt học: mọi cặp (người, khóa) của data_cf_4114 chưa có trong DB, kể cả của người cũ (đã đồng bộ thì 0 dòng).
  Quy ước như migrate_cf_history: source = 'dataset', dataset_split = 'cf' (ngoài giao thức đánh giá 278 khóa – train /
  val / test của 20.544 người cũ giữ nguyên, số đo trong báo cáo không đổi), status = completed (ứng dụng chỉ có
  một trạng thái "đã học"), rating làm tròn 1..5, ngày = ngày review.
- Thứ tự: id được cấp theo (người, train → val → test, thứ tự dòng trong file) = đúng trình tự thời gian của
  data_cf_4114 (sắp theo ngày rồi thời điểm review) → Markov (sắp theo ngày, rồi id) đếm đúng lượt chuyển kể cả khi hai
  khóa cùng ngày.

Ghi bằng COPY trong MỘT giao dịch (lỗi giữa chừng → không ghi gì), rồi ANALYZE. Rollback xác định người cần xóa bằng
chính dữ liệu nguồn (userId của data_cf_4114 không thuộc data_app_can_bang/nguoi_hoc.csv), không cần cột đánh dấu.
Backend tự dựng lại Markov / độ phổ biến khi số lượt học thay đổi (hybrid_service.interactions_stamp).
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sqlalchemy import func, select, text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db import models as M  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402

log = logging.getLogger("migrate_cf_users")
SRC = ROOT.parents[1] / "data_cf_4114"
OLD_USERS = ROOT.parents[1] / "data_app_can_bang" / "nguoi_hoc.csv"
TAG = "cf"
SPLITS = ("train", "val", "test")


def load_source() -> pd.DataFrame:
    """Mọi lượt học của data_cf_4114 theo đúng trình tự thời gian của từng người (cột seq)."""
    parts = []
    for k, s in enumerate(SPLITS):
        d = pd.read_csv(SRC / f"{s}.csv", usecols=["userId", "courseId", "ngay", "rating", "hoan_thanh"],
                        dtype={"courseId": str})
        d["sp"], d["row"] = k, np.arange(len(d))
        parts.append(d)
    d = pd.concat(parts, ignore_index=True).sort_values(["userId", "sp", "row"], kind="stable")
    d["seq"] = d.groupby("userId").cumcount()
    return d.drop(columns=["sp", "row"]).reset_index(drop=True)


def new_user_ids(src: pd.DataFrame) -> np.ndarray:
    old = set(pd.read_csv(OLD_USERS, usecols=["userId"]).userId.astype(np.int64))
    return np.array(sorted(set(src.userId.astype(np.int64)) - old), np.int64)


def status_of(h: pd.Series) -> np.ndarray:
    return np.full(len(h), "completed")  # mọi review = một lượt đã học


def rating_of(r: pd.Series) -> pd.Series:
    return r.round().clip(1, 5).astype("Int64")


def plan(db, src: pd.DataFrame) -> tuple[np.ndarray, pd.DataFrame]:
    """(userId cần tạo, các lượt cần thêm – user_id DB là NaN với người chưa tạo)."""
    new = new_user_ids(src)
    have_u = dict(db.execute(select(M.User.dataset_user_id, M.User.id).where(M.User.is_dataset_user)).all())
    clash = [int(u) for u in new if int(u) in have_u]
    if clash:
        raise SystemExit(f"{len(clash)} người 'mới' đã có trong DB (vd. {clash[:3]}) – đã apply? chạy rollback trước")
    courses = dict(db.execute(select(M.Course.course_key, M.Course.id)).all())
    src = src.assign(course_id=src.courseId.map(courses), user_id=src.userId.map(have_u))
    if src.course_id.isna().any():
        raise SystemExit(f"{int(src.course_id.isna().sum())} lượt có courseId không có trong DB – dừng")
    src["course_id"] = src.course_id.astype(np.int64)
    # cặp (người, khóa) lặp trong nguồn: giữ lượt sau cùng (như migrate_cf_history)
    src = src.drop_duplicates(["userId", "course_id"], keep="last")
    old = src[src.user_id.notna()]
    have = set(db.execute(select(M.Interaction.user_id, M.Interaction.course_id)).all())
    keep_old = [(int(u), int(c)) not in have for u, c in zip(old.user_id, old.course_id)]
    rows = pd.concat([old[keep_old], src[src.user_id.isna()]]).sort_values(["userId", "seq"], kind="stable")
    return new, rows


def copy_rows(cur, table: str, cols: list[str], rows) -> None:
    with cur.copy(f"COPY {table} ({', '.join(cols)}) FROM STDIN") as cp:
        for r in rows:
            cp.write_row(r)


def report(db, title: str) -> None:
    q = lambda s: db.execute(text(s)).one()  # noqa: E731
    u = q("SELECT count(*), count(*) FILTER (WHERE is_dataset_user) FROM users")
    i = q("SELECT count(*), count(DISTINCT user_id), count(DISTINCT course_id) FROM interactions")
    b = db.execute(text("SELECT CASE WHEN c.vector_index < 278 THEN '278 khóa thực nghiệm' ELSE '3.836 khóa mở rộng' END, "
                        "count(*) FROM interactions x JOIN courses c ON c.id = x.course_id GROUP BY 1 ORDER BY 1")).all()
    log.info("%s: %d tài khoản (%d người học dataset) | %d lượt học của %d người trên %d khóa | %s", title, u[0], u[1],
             i[0], i[1], i[2], ", ".join(f"{k}: {v:,}" for k, v in b))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["dry-run", "apply", "rollback"])
    a = ap.parse_args()
    t0 = time.time()
    src = load_source()
    with SessionLocal() as db:
        report(db, "Trước")
        if a.cmd == "rollback":
            ids = [int(x) for x in new_user_ids(src)]
            n = 0
            for b0 in range(0, len(ids), 10000):
                n += db.execute(M.User.__table__.delete().where(M.User.is_dataset_user,
                                                                 M.User.dataset_user_id.in_(ids[b0:b0 + 10000]))).rowcount
            db.commit()
            db.execute(text("ANALYZE users; ANALYZE learner_profiles; ANALYZE interactions"))
            log.info("Đã xóa %d người học (lượt học, hồ sơ xóa theo CASCADE)", n)
            report(db, "Sau")
            return

        new, rows = plan(db, src)
        if (new >= 10 ** 10).any():
            raise SystemExit("Có người Udemy chưa có trong DB – dữ liệu nguồn khác dự kiến, dừng")
        n_old = int(rows.user_id.notna().sum())
        st = pd.Series(status_of(rows.hoan_thanh)).value_counts().to_dict()
        log.info("Sẽ thêm %d người học (hồ sơ trống) và %d lượt học (%d của người mới, %d của người cũ) trên %d khóa; "
                 "trạng thái %s", len(new), len(rows), len(rows) - n_old, n_old, rows.course_id.nunique(), st)
        if a.cmd == "dry-run":
            return

        s = get_settings()
        pw = hash_password(s.demo_password)
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        cur = db.connection().connection.cursor()
        copy_rows(cur, "users", ["email", "password_hash", "full_name", "role", "is_active", "is_dataset_user",
                                 "dataset_user_id", "created_at"],
                  ((f"learner{u}@dataset.local", pw, f"Người học #{u}", "user", True, True, int(u), now) for u in new))
        umap = dict(db.execute(select(M.User.dataset_user_id, M.User.id).where(
            M.User.is_dataset_user, M.User.dataset_user_id.in_([int(u) for u in new]))).all()) if len(new) else {}
        if len(umap) != len(new):
            raise SystemExit(f"Tạo {len(new)} người nhưng chỉ tìm lại được {len(umap)} – hủy")
        copy_rows(cur, "learner_profiles", ["user_id", "onboarding_completed", "updated_at"],
                  ((umap[int(u)], True, now) for u in new))
        uid = rows.user_id.where(rows.user_id.notna(), rows.userId.map(umap)).astype(np.int64)
        status, rating = status_of(rows.hoan_thanh), rating_of(rows.rating)
        dates = pd.to_datetime(rows.ngay).dt.date
        copy_rows(cur, "interactions", ["user_id", "course_id", "status", "rating", "interaction_date", "source",
                                        "dataset_split", "created_at", "updated_at"],
                  ((int(u), int(c), st_, None if pd.isna(r) else int(r), d, "dataset", TAG, now, now)
                   for u, c, st_, r, d in zip(uid, rows.course_id, status, rating, dates)))
        db.commit()
        log.info("Đã ghi trong %.0fs – ANALYZE …", time.time() - t0)
        db.execute(text("ANALYZE users; ANALYZE learner_profiles; ANALYZE interactions"))
        db.commit()
        report(db, "Sau")
        log.info("Hoàn tất trong %.0fs", time.time() - t0)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
