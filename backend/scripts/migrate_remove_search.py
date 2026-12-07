"""Migration 07/12/2026: gỡ chức năng Semantic Search → gỡ bảng nhật ký `search_logs`.

    python -m scripts.migrate_remove_search status
    python -m scripts.migrate_remove_search apply      # backup toàn bộ dòng → DROP TABLE
    python -m scripts.migrate_remove_search rollback   # tạo lại bảng + nạp lại dòng từ backup gần nhất

Không bảng nào tham chiếu tới search_logs. Sự kiện "search" cũ trong activity_logs được giữ (lịch sử hoạt động).
Mã nguồn đã gỡ: backups/removed_semantic_search_*.zip.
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

log = logging.getLogger("migrate_remove_search")
BACKUP_DIR = ROOT / "backups"
TABLE = "search_logs"
DDL = """
CREATE TABLE search_logs (
    id BIGSERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users (id) ON DELETE CASCADE,
    query VARCHAR(1000) NOT NULL,
    mode VARCHAR(10) NOT NULL,
    top_k INTEGER NOT NULL,
    n_results INTEGER NOT NULL,
    top_course_ids VARCHAR(400),
    latency_ms FLOAT NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL
);
CREATE INDEX ix_search_user_time ON search_logs (user_id, created_at);
"""
PATTERN = "search_logs_2*.json"


def exists() -> bool:
    return TABLE in inspect(engine).get_table_names()


def status() -> dict:
    if not exists():
        return {"table_exists": False, "backups": [p.name for p in sorted(BACKUP_DIR.glob(PATTERN))]}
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
        path = BACKUP_DIR / f"search_logs_{datetime.now():%Y%m%d_%H%M%S}.json"
        path.write_text(json.dumps({"created_at": datetime.now().isoformat(), "rows": rows}, ensure_ascii=False),
                        encoding="utf-8")
        c.execute(text(f"DROP TABLE {TABLE}"))
    log.info("Backup %d dòng → %s; đã DROP TABLE %s", len(rows), path.name, TABLE)


def rollback() -> None:
    if exists():
        log.info("Bảng %s vẫn còn – không cần rollback", TABLE)
        return
    files = sorted(BACKUP_DIR.glob(PATTERN))
    with engine.begin() as c:
        c.execute(text(DDL))
        if files:
            rows = json.loads(files[-1].read_text(encoding="utf-8"))["rows"]
            for r in rows:
                c.execute(text(f"INSERT INTO {TABLE} ({', '.join(r)}) VALUES ({', '.join(':' + k for k in r)})"), r)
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
