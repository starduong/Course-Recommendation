"""Migration 07/12/2026: gỡ tầng giải thích rule-based + AI (Gemini RAG) → gỡ bảng cache `ai_explanations`.

    python -m scripts.migrate_remove_ai_explanations status
    python -m scripts.migrate_remove_ai_explanations apply      # backup toàn bộ dòng → DROP TABLE
    python -m scripts.migrate_remove_ai_explanations rollback   # tạo lại bảng + nạp lại dòng từ backup gần nhất

Bảng chỉ là cache (giải thích AI đã qua kiểm tra), không có bảng nào tham chiếu tới. Lời giải thích hiện nay là bằng
chứng do engine lai tính trực tiếp (item.reasons), không cần lưu.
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

from app.db.session import engine  # noqa: E402

log = logging.getLogger("migrate_remove_ai_explanations")
BACKUP_DIR = ROOT / "backups"
TABLE = "ai_explanations"
DDL = """
CREATE TABLE ai_explanations (
    id BIGSERIAL PRIMARY KEY,
    cache_key VARCHAR(64) NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    course_id INTEGER NOT NULL REFERENCES courses (id) ON DELETE CASCADE,
    model VARCHAR(60) NOT NULL,
    prompt_version VARCHAR(20) NOT NULL,
    summary TEXT NOT NULL,
    bullets TEXT NOT NULL,
    context TEXT NOT NULL,
    latency_ms FLOAT NOT NULL,
    hits INTEGER NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL,
    last_used_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL
);
CREATE INDEX ix_aiexpl_last_used ON ai_explanations (last_used_at);
CREATE INDEX ix_aiexpl_user ON ai_explanations (user_id);
"""


def exists() -> bool:
    return TABLE in inspect(engine).get_table_names()


def status() -> dict:
    if not exists():
        return {"table_exists": False, "backups": [p.name for p in sorted(BACKUP_DIR.glob("ai_explanations_2*.json"))]}
    with engine.connect() as c:
        return {"table_exists": True, "rows": c.execute(text(f"SELECT count(*) FROM {TABLE}")).scalar()}


def apply() -> None:
    if not exists():
        log.info("Bảng %s đã được gỡ trước đó – không làm gì", TABLE)
        return
    BACKUP_DIR.mkdir(exist_ok=True)
    with engine.begin() as c:
        rows = [{k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in r._mapping.items()}
                for r in c.execute(text(f"SELECT * FROM {TABLE} ORDER BY id"))]
        path = BACKUP_DIR / f"ai_explanations_{datetime.now():%Y%m%d_%H%M%S}.json"
        path.write_text(json.dumps({"created_at": datetime.now().isoformat(), "rows": rows}, ensure_ascii=False),
                        encoding="utf-8")
        c.execute(text(f"DROP TABLE {TABLE}"))
    log.info("Backup %d dòng → %s; đã DROP TABLE %s", len(rows), path.name, TABLE)


def rollback() -> None:
    files = sorted(BACKUP_DIR.glob("ai_explanations_2*.json"))
    if exists():
        log.info("Bảng %s vẫn còn – không cần rollback", TABLE)
        return
    with engine.begin() as c:
        c.execute(text(DDL))
        if files:
            rows = json.loads(files[-1].read_text(encoding="utf-8"))["rows"]
            for r in rows:
                cols = ", ".join(r)
                c.execute(text(f"INSERT INTO {TABLE} ({cols}) VALUES ({', '.join(':' + k for k in r)})"), r)
            c.execute(text(f"SELECT setval(pg_get_serial_sequence('{TABLE}', 'id'), coalesce(max(id), 1)) FROM {TABLE}"))
            log.info("Đã tạo lại %s và nạp %d dòng từ %s", TABLE, len(rows), files[-1].name)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["status", "apply", "rollback"])
    a = ap.parse_args()
    if a.action == "apply":
        apply()
        from scripts.init_db import export_ddl
        export_ddl(ROOT.parent / "database" / "schema.sql")
    elif a.action == "rollback":
        rollback()
    print(json.dumps(status(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
