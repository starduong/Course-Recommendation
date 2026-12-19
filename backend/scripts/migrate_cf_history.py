"""Đồng bộ lịch sử học của tài khoản dataset với dữ liệu CF 4.114 khóa (data_cf_4114).

    python -m scripts.migrate_cf_history dry-run     # đếm, không ghi
    python -m scripts.migrate_cf_history apply       # sao lưu (pg_dump) rồi thêm các lượt còn thiếu
    python -m scripts.migrate_cf_history rollback    # xóa đúng các lượt đã thêm (dataset_split = 'cf')

Lý do: DB chỉ có lượt học của bộ đánh giá cân bằng (data_Final_can_bang: 97.719 lượt, 278 khóa), còn mô hình NCF đang
phục vụ và Markov trực tuyến cần lịch sử trên cả 4.114 khóa. data_cf_4114 có thêm các review của CÙNG người học trên
các khóa ngoài 278 khóa → chỉ THÊM lượt (người đã có trong DB, cặp người–khóa chưa có); không sửa / xóa dòng cũ, không
tạo người mới.

Quy ước dòng thêm: source = 'dataset', dataset_split = 'cf' (phân biệt với train / val / test của bộ đánh giá),
status theo hoan_thanh (1 → completed, 0 → in_progress, trống → completed), rating làm tròn 1..5, ngày = ngày review.
"""
from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
from sqlalchemy import delete, func, select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db import models as M  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402

log = logging.getLogger("migrate_cf_history")
SRC = ROOT.parents[1] / "data_cf_4114"
TAG = "cf"


def _status(v) -> str:
    return "in_progress" if pd.notna(v) and int(v) == 0 else "completed"


def _rating(v):
    return None if pd.isna(v) else int(min(5, max(1, round(float(v)))))


def missing_rows(db) -> pd.DataFrame:
    k = pd.concat([pd.read_csv(SRC / f"{s}.csv", dtype={"courseId": str}) for s in ("train", "val", "test")])
    users = dict(db.execute(select(M.User.dataset_user_id, M.User.id).where(M.User.is_dataset_user)).all())
    courses = dict(db.execute(select(M.Course.course_key, M.Course.id)).all())
    have = set(db.execute(select(M.Interaction.user_id, M.Interaction.course_id)).all())
    k = k[k.userId.isin(users.keys())].copy()
    k["user_id"] = k.userId.map(users)
    k["course_id"] = k.courseId.map(courses)
    unknown = int(k.course_id.isna().sum())
    if unknown:
        raise SystemExit(f"{unknown} lượt có courseId không có trong DB – dừng")
    k["course_id"] = k.course_id.astype(int)
    k = k.sort_values("ngay").drop_duplicates(["user_id", "course_id"], keep="last")
    return k[[(u, c) not in have for u, c in zip(k.user_id, k.course_id)]]


def backup() -> Path:
    s = get_settings()
    d = ROOT / "backups" / f"cf_history_{datetime.now():%Y%m%d_%H%M%S}"
    d.mkdir(parents=True)
    pg = Path(r"C:\Program Files\PostgreSQL\17\bin\pg_dump.exe")
    env = {**os.environ, "PGPASSWORD": s.db_password or ""}
    subprocess.run([str(pg), "-h", s.db_host, "-p", str(s.db_port), "-U", s.db_user, "-d", s.db_name, "-Fc",
                    "-t", "interactions", "-f", str(d / "interactions_before.dump")], check=True, env=env)
    log.info("Sao lưu bảng interactions → %s", d)
    return d


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["dry-run", "apply", "rollback"])
    a = ap.parse_args()
    with SessionLocal() as db:
        if a.cmd == "rollback":
            backup()
            n = db.execute(delete(M.Interaction).where(M.Interaction.dataset_split == TAG)).rowcount
            db.commit()
            log.info("Đã xóa %d lượt (dataset_split = '%s')", n, TAG)
            return
        if db.scalar(select(func.count()).select_from(M.Interaction).where(M.Interaction.dataset_split == TAG)):
            raise SystemExit("Đã có lượt dataset_split = 'cf' – migration đã chạy (rollback trước nếu muốn chạy lại)")
        rows = missing_rows(db)
        log.info("Thiếu %d lượt của %d người trên %d khóa (trạng thái: %s)", len(rows), rows.user_id.nunique(),
                 rows.course_id.nunique(), rows.hoan_thanh.map(_status).value_counts().to_dict())
        if a.cmd == "dry-run":
            return
        backup()
        db.add_all([M.Interaction(user_id=int(r.user_id), course_id=int(r.course_id), status=_status(r.hoan_thanh),
                                  rating=_rating(r.rating), interaction_date=pd.Timestamp(r.ngay).date(),
                                  source="dataset", dataset_split=TAG) for r in rows.itertuples()])
        db.commit()
        log.info("Đã thêm %d lượt. Tổng interactions: %d", len(rows),
                 db.scalar(select(func.count()).select_from(M.Interaction)))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
