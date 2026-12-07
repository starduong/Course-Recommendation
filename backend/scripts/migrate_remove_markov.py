"""Migration 07/12/2026: bỏ thuật toán Markov bậc 1 và đường gợi ý cũ (Baseline) khỏi ứng dụng.

    python -m scripts.migrate_remove_markov status
    python -m scripts.migrate_remove_markov apply      # backup + xóa dòng model_registry của artifact đã gỡ
    python -m scripts.migrate_remove_markov rollback   # nạp lại các dòng từ backup gần nhất

Artifact đã gỡ (transition.npy = Markov, popularity.npy, G_bm25.npy, ncf_neumf.pt, ncf_users.json, parity_report.json)
và mã nguồn cũ được nén ở backups/removed_markov_legacy_*.zip. Chỉ còn artifact `emb` (chỉ mục tìm kiếm).
Mô hình lai không có Markov được huấn luyện lại bằng scripts/build_hybrid.py (phiên bản mới trong rec_model_versions).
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

from sqlalchemy import text  # noqa: E402

from app.db.session import engine  # noqa: E402

log = logging.getLogger("migrate_remove_markov")
BACKUP_DIR = ROOT / "backups"
REMOVED = ("bm25", "transition", "popularity", "ncf", "ncf_users")


def status() -> dict:
    with engine.connect() as c:
        return {"model_registry": [dict(r._mapping) for r in c.execute(text("SELECT name, version, file_name FROM model_registry ORDER BY id"))]}


def apply() -> None:
    BACKUP_DIR.mkdir(exist_ok=True)
    with engine.begin() as c:
        rows = [{k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in r._mapping.items()}
                for r in c.execute(text("SELECT * FROM model_registry WHERE name = ANY(:n) ORDER BY id"), {"n": list(REMOVED)})]
        if not rows:
            log.info("Không còn dòng nào cần gỡ")
            return
        path = BACKUP_DIR / f"model_registry_markov_{datetime.now():%Y%m%d_%H%M%S}.json"
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        c.execute(text("DELETE FROM model_registry WHERE name = ANY(:n)"), {"n": list(REMOVED)})
        log.info("Backup + xóa %d dòng model_registry → %s", len(rows), path.name)


def rollback() -> None:
    files = sorted(BACKUP_DIR.glob("model_registry_markov_*.json"))
    if not files:
        log.info("Không có backup")
        return
    rows = json.loads(files[-1].read_text(encoding="utf-8"))
    with engine.begin() as c:
        for r in rows:
            c.execute(text("INSERT INTO model_registry (id, name, version, file_name, sha256, info, created_at) "
                           "VALUES (:id, :name, :version, :file_name, :sha256, :info, CAST(:created_at AS timestamp)) "
                           "ON CONFLICT DO NOTHING"), r)
    log.info("Nạp lại %d dòng từ %s (file artifact lấy lại từ backups/removed_markov_legacy_*.zip)", len(rows), files[-1].name)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["status", "apply", "rollback"])
    a = ap.parse_args()
    {"apply": apply, "rollback": rollback}.get(a.action, lambda: None)()
    print(json.dumps(status(), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
