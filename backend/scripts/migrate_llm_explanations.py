"""Migration cho tầng giải thích LLM (docs/LLM_EXPLANATION_PLAN.md) – chỉ THÊM, không sửa/xóa dữ liệu cũ.

    python -m scripts.migrate_llm_explanations status     # xem trạng thái (không ghi gì)
    python -m scripts.migrate_llm_explanations apply      # backup trạng thái lược đồ -> thêm cột + bảng
    python -m scripts.migrate_llm_explanations rollback   # gỡ cột recommendation_items.facts + bảng llm_explanations

Thay đổi:
1. recommendation_items.facts TEXT NULL    – dữ kiện ẩn danh cho LLM (các run cũ giữ NULL)
2. bảng llm_explanations                   – cache câu giải thích đã qua kiểm tra độ trung thực

An toàn: `apply` ghi file backups/llm_migration_<ts>.json (trạng thái trước khi chạy, số dòng các bảng liên quan),
mọi lệnh đều IF NOT EXISTS nên chạy lại nhiều lần vẫn an toàn. `rollback` chỉ xóa đúng phần do migration này thêm
(dữ liệu gợi ý gốc không bị đụng tới; chỉ mất cache giải thích và cột facts).
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import inspect, text  # noqa: E402

from app.db import models as M  # noqa: E402
from app.db.session import engine  # noqa: E402

log = logging.getLogger("migrate_llm")
BACKUP_DIR = ROOT / "backups"


def state() -> dict:
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    cols = {c["name"] for c in insp.get_columns("recommendation_items")} if "recommendation_items" in tables else set()
    with engine.connect() as c:
        counts = {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar()
                  for t in ("recommendation_runs", "recommendation_items", "llm_explanations") if t in tables}
    return {"has_facts_column": "facts" in cols, "has_llm_table": "llm_explanations" in tables, "row_counts": counts}


def apply() -> None:
    before = state()
    BACKUP_DIR.mkdir(exist_ok=True)
    f = BACKUP_DIR / f"llm_migration_{datetime.now():%Y%m%d_%H%M%S}.json"
    f.write_text(json.dumps({"created_at": datetime.now().isoformat(), "before": before}, indent=2), encoding="utf-8")
    log.info("Đã ghi backup trạng thái: %s", f)
    with engine.begin() as c:
        c.execute(text("ALTER TABLE recommendation_items ADD COLUMN IF NOT EXISTS facts TEXT"))
    M.LlmExplanation.__table__.create(engine, checkfirst=True)
    after = state()
    assert after["row_counts"].get("recommendation_items") == before["row_counts"].get("recommendation_items")
    log.info("Hoàn tất: %s", after)


def rollback() -> None:
    log.warning("Gỡ cột recommendation_items.facts và bảng llm_explanations")
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS llm_explanations"))
        c.execute(text("ALTER TABLE recommendation_items DROP COLUMN IF EXISTS facts"))
    log.info("Sau rollback: %s", state())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["status", "apply", "rollback"])
    a = ap.parse_args()
    if a.cmd == "status":
        print(json.dumps(state(), indent=2))
    elif a.cmd == "apply":
        apply()
    else:
        rollback()


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
