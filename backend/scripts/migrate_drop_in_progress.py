"""Bỏ trạng thái `in_progress`: ứng dụng chỉ có MỘT trạng thái "đã học" là `completed` (+ `not_learned`).

    python -m scripts.migrate_drop_in_progress dry-run   # đếm, không ghi
    python -m scripts.migrate_drop_in_progress apply     # gộp in_progress → completed, siết CHECK (một giao dịch)

- Trước đây "đã học" = {in_progress, completed} (models.LEARNED_STATUSES), nên gộp in_progress vào completed KHÔNG đổi
  lịch sử gợi ý, ma trận Markov, độ phổ biến hay Knowledge & Skills – chỉ đổi nhãn hiển thị.
- `updated_at` giữ nguyên (đây là chuẩn hóa giá trị, không phải thao tác của người học).
- CHECK ck_interaction_status: status IN ('completed', 'not_learned') – trùng models.INTERACTION_STATUSES.
Chạy lại an toàn: không còn dòng in_progress thì chỉ đặt lại CHECK.
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402

from app.db import models as M  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402

log = logging.getLogger("migrate_drop_in_progress")
CHECK = "status IN (" + ", ".join(f"'{s}'" for s in M.INTERACTION_STATUSES) + ")"


def counts(db) -> dict:
    return {f"{s} / {sp or 'web'}": n for s, sp, n in db.execute(text(
        "SELECT status, dataset_split, count(*) FROM interactions GROUP BY 1, 2 ORDER BY 1, 2")).all()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["dry-run", "apply"])
    a = ap.parse_args()
    assert M.INTERACTION_STATUSES == ("completed", "not_learned"), "models.py chưa bỏ in_progress"
    with SessionLocal() as db:
        log.info("Trước: %s", counts(db))
        n = db.execute(text("SELECT count(*) FROM interactions WHERE status = 'in_progress'")).scalar()
        log.info("Sẽ chuyển %d lượt in_progress → completed; CHECK mới: %s", n, CHECK)
        if a.cmd == "dry-run":
            return
        db.execute(text("ALTER TABLE interactions DROP CONSTRAINT IF EXISTS ck_interaction_status"))
        done = db.execute(text("UPDATE interactions SET status = 'completed' WHERE status = 'in_progress'")).rowcount
        db.execute(text(f"ALTER TABLE interactions ADD CONSTRAINT ck_interaction_status CHECK ({CHECK})"))
        db.commit()
        db.execute(text("ANALYZE interactions"))
        db.commit()
        log.info("Đã chuyển %d lượt. Sau: %s", done, counts(db))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
