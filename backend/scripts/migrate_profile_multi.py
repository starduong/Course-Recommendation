"""Cho phép chọn NHIỀU ngành học và NHIỀU mục tiêu nghề nghiệp (tối đa 5 mỗi loại) – yêu cầu 23/12/2026.

    python -m scripts.migrate_profile_multi dry-run    # in kế hoạch, không ghi
    python -m scripts.migrate_profile_multi apply      # tạo bảng + nới CHECK (một giao dịch), xuất lại schema.sql
    python -m scripts.migrate_profile_multi rollback   # xóa bảng bổ sung + chunk field_k / career_k, trả CHECK cũ

- Bảng mới `learner_profile_extras`: ngành / nghề thứ 2…5 của một hồ sơ (lựa chọn thứ nhất vẫn ở learner_profiles,
  nên 78.512 hồ sơ hiện có KHÔNG phải chuyển dữ liệu và mọi số đo của mô hình giữ nguyên).
- CHECK ck_profile_chunk_key của learner_profile_chunks nhận thêm chunk "field_2…field_5", "career_2…career_5"
  (văn bản = định nghĩa CIP / mô tả nghề O*NET của lựa chọn bổ sung; vector BGE-M3 lưu như chunk chính).
Chạy lại an toàn: bảng đã có thì chỉ đặt lại CHECK.
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import inspect, text  # noqa: E402

from app.db import models as M  # noqa: E402
from app.db.session import engine  # noqa: E402
from recsys.hybrid import config as HC  # noqa: E402

log = logging.getLogger("migrate_profile_multi")
TABLE = M.LearnerProfileExtra.__table__
OLD_KEYS = ("field", "career", "interests")


def _check(keys) -> str:
    return "chunk_key IN (" + ", ".join(f"'{k}'" for k in keys) + ")"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["dry-run", "apply", "rollback"])
    a = ap.parse_args()
    assert set(M.PROFILE_CHUNK_KEYS) == set(OLD_KEYS) | set(HC.PROFILE_VARIANT_KEYS), \
        "models.PROFILE_CHUNK_KEYS lệch recsys.hybrid.config.PROFILE_VARIANT_KEYS"
    assert M.MAX_PROFILE_CHOICES == HC.MAX_PROFILE_CHOICES
    exists = TABLE.name in inspect(engine).get_table_names()
    log.info("Bảng %s: %s · CHECK mới: %s", TABLE.name, "đã có" if exists else "sẽ tạo", _check(M.PROFILE_CHUNK_KEYS))
    if a.cmd == "dry-run":
        return
    with engine.begin() as c:
        if a.cmd == "apply":
            TABLE.create(c, checkfirst=True)
            c.execute(text("ALTER TABLE learner_profile_chunks DROP CONSTRAINT IF EXISTS ck_profile_chunk_key"))
            c.execute(text("ALTER TABLE learner_profile_chunks ADD CONSTRAINT ck_profile_chunk_key "
                           f"CHECK ({_check(M.PROFILE_CHUNK_KEYS)})"))
        else:
            n = c.execute(text("DELETE FROM learner_profile_chunks WHERE NOT (" + _check(OLD_KEYS) + ")")).rowcount
            c.execute(text(f"DROP TABLE IF EXISTS {TABLE.name}"))
            c.execute(text("ALTER TABLE learner_profile_chunks DROP CONSTRAINT IF EXISTS ck_profile_chunk_key"))
            c.execute(text(f"ALTER TABLE learner_profile_chunks ADD CONSTRAINT ck_profile_chunk_key CHECK ({_check(OLD_KEYS)})"))
            log.info("Đã xóa %d chunk bổ sung", n)
    if a.cmd == "apply":
        from scripts.init_db import export_ddl
        export_ddl(ROOT.parent / "database" / "schema.sql")
    log.info("Xong: %s", a.cmd)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
