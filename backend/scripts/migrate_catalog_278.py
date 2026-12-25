"""Thu catalog web từ 4.114 khóa về đúng 278 khóa / 20.544 người học / 97.719 lượt của notebook
BaoCao54_Final_can_bang.ipynb (nhánh git `catalog-278`; nhánh `main` giữ bản 4.114 khóa).

    python -m scripts.migrate_catalog_278 status
    python -m scripts.migrate_catalog_278 apply                     # pg_dump toàn bộ DB → xóa phần ngoài notebook (1 giao dịch)
    python -m scripts.migrate_catalog_278 rollback --dump <file>    # pg_restore bản 4.114 khóa (backend phải đang tắt)

apply (DỪNG backend trước):
  1. Sao lưu `pg_dump -Fc` toàn bộ DB vào D:\\DATN\\_archive\\catalog_4114_<ts>\\courserec_4114.dump (+ chép thư mục artifact
     của phiên bản mô hình đang hoạt động), kiểm tra bản sao lưu bằng `pg_restore --list`.
  2. Một giao dịch:
     - xóa người học dataset KHÔNG có lượt train/val/test (57.968 người chỉ có dữ liệu CF Kaggle – data_cf_4114);
     - xóa mọi lượt `dataset_split = 'cf'` (lượt bổ sung từ dữ liệu CF, notebook không có);
     - xóa khóa vector_index ≥ 278 (3.836 khóa Coursera phổ biến) cùng chunk / vector / BM25 / kỹ năng / danh mục của chúng;
       lần gợi ý cũ có khóa này bị xóa, nhật ký hoạt động giữ dòng nhưng bỏ liên kết khóa; kỹ năng mồ côi bị xóa;
     - kiểm tra: 278 khóa, 97.719 lượt train/val/test, 20.544 người học dataset, khóa khớp khoa_hoc.csv của notebook.
  Tài khoản không phải dataset (admin, tài khoản web) và lượt `web` của họ được giữ.
Script chạy trên lược đồ CŨ (27 bảng, như bản dump của nhánh main). Sau apply: đặt DATA_DIR=../../data_Final_can_bang
trong backend/.env rồi chạy
  python -m scripts.migrate_schema_compact apply                                     (gọn lược đồ 27 → 19 bảng)
  python -m scripts.extend_hybrid_catalog --from-build logs/hybrid_eval_<ts>.pkl     (bản build --lambda-max 0.55)
Quay lại 4.114 khóa: `git switch main` + `rollback --dump …` + DATA_DIR=../../data_app_can_bang (docs/CATALOG_278.md).
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.session import engine  # noqa: E402
from scripts.migrate_db_optimize import PG_BIN  # noqa: E402

log = logging.getLogger("migrate_catalog_278")
N_COURSES, N_SPLIT_ROWS, N_DATASET_USERS = 278, 97_719, 20_544
NOTEBOOK_DATA = ROOT.parents[1] / "data_Final_can_bang"
ARCHIVE = ROOT.parents[1] / "_archive"


def _q(c, sql: str, **kw):
    return c.execute(text(sql), kw)


def status() -> dict:
    with engine.connect() as c:
        one = lambda sql: _q(c, sql).scalar()  # noqa: E731
        return {
            "courses": one("SELECT count(*) FROM courses"),
            "courses_outside_notebook": one(f"SELECT count(*) FROM courses WHERE vector_index >= {N_COURSES}"),
            "users_dataset": one("SELECT count(*) FROM users WHERE is_dataset_user"),
            "users_dataset_without_split_rows": one(
                "SELECT count(*) FROM users u WHERE u.is_dataset_user AND NOT EXISTS (SELECT 1 FROM interactions i "
                "WHERE i.user_id = u.id AND i.dataset_split IN ('train', 'val', 'test'))"),
            "users_other": one("SELECT count(*) FROM users WHERE NOT is_dataset_user"),
            "interactions": dict(_q(c, "SELECT coalesce(dataset_split, 'web'), count(*) FROM interactions GROUP BY 1").all()),
            "active_version": one("SELECT version FROM rec_model_versions WHERE is_active"),
            "db_size": one("SELECT pg_size_pretty(pg_database_size(current_database()))"),
        }


def backup() -> Path:
    s = get_settings()
    d = ARCHIVE / f"catalog_4114_{datetime.now():%Y%m%d_%H%M%S}"
    d.mkdir(parents=True)
    f = d / "courserec_4114.dump"
    env = {**os.environ, "PGPASSWORD": s.db_password or ""}
    subprocess.run([str(PG_BIN / "pg_dump.exe"), "-h", s.db_host, "-p", str(s.db_port), "-U", s.db_user,
                    "-d", s.db_name, "-Fc", "-f", str(f)], check=True, env=env)
    lst = subprocess.run([str(PG_BIN / "pg_restore.exe"), "--list", str(f)], check=True, capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stdout
    if "TABLE DATA public courses" not in lst or "TABLE DATA public interactions" not in lst:
        raise SystemExit(f"Bản sao lưu {f} không đầy đủ – dừng, DB chưa bị sửa")
    with engine.connect() as c:
        adir = _q(c, "SELECT artifact_dir FROM rec_model_versions WHERE is_active").scalar()
        meta = {"status": status(), "artifact_dir": adir, "data_dir": "../../data_app_can_bang",
                "git": "nhánh main (catalog 4.114 khóa)", "created_at": datetime.now().isoformat()}
    if adir and (s.artifacts_dir / adir).is_dir():
        shutil.copytree(s.artifacts_dir / adir, d / "artifacts" / adir)
    (d / "manifest.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    log.info("Sao lưu: %s (%.0f MB) + artifact %s", f, f.stat().st_size / 2**20, adir)
    return f


def apply() -> None:
    st = status()
    if st["courses_outside_notebook"] == 0 and st["courses"] == N_COURSES:
        log.info("DB đã ở catalog 278 khóa – không làm gì")
        return
    nb = pd.read_csv(NOTEBOOK_DATA / "khoa_hoc.csv", dtype={"courseId": str}, usecols=["courseId"], low_memory=False)
    if len(nb) != N_COURSES:
        raise SystemExit(f"{NOTEBOOK_DATA / 'khoa_hoc.csv'} có {len(nb)} khóa, cần {N_COURSES}")
    dump = backup()
    with engine.begin() as c:
        keys = [k for (k,) in _q(c, f"SELECT course_key FROM courses WHERE vector_index < {N_COURSES} ORDER BY vector_index")]
        if keys != nb.courseId.tolist():
            raise SystemExit("278 khóa đầu (vector_index) khác khoa_hoc.csv của notebook – dừng, không sửa gì")
        n_users = _q(c, "DELETE FROM users u WHERE u.is_dataset_user AND NOT EXISTS (SELECT 1 FROM interactions i "
                        "WHERE i.user_id = u.id AND i.dataset_split IN ('train', 'val', 'test'))").rowcount
        n_cf = _q(c, "DELETE FROM interactions WHERE dataset_split = 'cf'").rowcount
        gone = f"SELECT id FROM courses WHERE vector_index >= {N_COURSES}"
        left = _q(c, f"SELECT count(*) FROM interactions WHERE course_id IN ({gone})").scalar()
        if left:
            raise SystemExit(f"Còn {left} lượt học trên khóa ngoài 278 – dừng (giao dịch hủy)")
        n_runs = _q(c, f"DELETE FROM recommendation_runs WHERE id IN (SELECT DISTINCT run_id FROM recommendation_items "
                       f"WHERE course_id IN ({gone}))").rowcount
        n_logs = _q(c, f"UPDATE activity_logs SET course_id = NULL WHERE course_id IN ({gone})").rowcount
        n_saved = _q(c, f"DELETE FROM saved_courses WHERE course_id IN ({gone})").rowcount
        n_courses = _q(c, f"DELETE FROM courses WHERE vector_index >= {N_COURSES}").rowcount
        # lược đồ cũ (27 bảng) mới có bảng skills; lược đồ 19 bảng: nhãn đi theo khóa (course_tags, CASCADE)
        n_skills = (_q(c, "DELETE FROM skills s WHERE NOT EXISTS (SELECT 1 FROM course_skills cs WHERE cs.skill_id = s.id)")
                    .rowcount if _q(c, "SELECT to_regclass('skills')").scalar() else 0)
        chk = {
            "courses": _q(c, "SELECT count(*) FROM courses").scalar(),
            "split_rows": _q(c, "SELECT count(*) FROM interactions WHERE dataset_split IN ('train', 'val', 'test')").scalar(),
            "dataset_users": _q(c, "SELECT count(*) FROM users WHERE is_dataset_user").scalar(),
        }
        if chk != {"courses": N_COURSES, "split_rows": N_SPLIT_ROWS, "dataset_users": N_DATASET_USERS}:
            raise SystemExit(f"Kiểm tra sau khi xóa không khớp notebook: {chk} – giao dịch hủy")
    log.info("Đã xóa: %d người học CF, %d lượt cf, %d khóa, %d lần gợi ý cũ, %d kỹ năng mồ côi, %d khóa đã lưu; "
             "%d dòng nhật ký bỏ liên kết khóa. Còn: %s", n_users, n_cf, n_courses, n_runs, n_skills, n_saved, n_logs, chk)
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        _q(c, "VACUUM ANALYZE")
    log.info("Tiếp theo: DATA_DIR=../../data_Final_can_bang trong backend/.env → migrate_schema_compact apply → "
             "extend_hybrid_catalog --from-build <build --lambda-max 0.55>.pkl. Quay lại: rollback --dump %s", dump)


def rollback(dump: Path) -> None:
    if not dump.is_file():
        raise SystemExit(f"Không thấy {dump}")
    s = get_settings()
    log.info("Khôi phục %s vào %s (xóa rồi tạo lại mọi đối tượng)…", dump, s.db_name)
    engine.dispose()
    subprocess.run([str(PG_BIN / "pg_restore.exe"), "-h", s.db_host, "-p", str(s.db_port), "-U", s.db_user, "-d", s.db_name,
                    "--clean", "--if-exists", "--no-owner", "--single-transaction", str(dump)], check=True,
                   env={**os.environ, "PGPASSWORD": s.db_password or ""})
    log.info("Đã khôi phục: %s. Nhớ: git switch main, DATA_DIR=../../data_app_can_bang, khởi động lại backend.", status())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["status", "apply", "rollback"])
    ap.add_argument("--dump", type=Path, help="rollback: file courserec_4114.dump do apply tạo")
    a = ap.parse_args()
    if a.action == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=1, default=str))
    elif a.action == "apply":
        apply()
    else:
        if a.dump is None:
            raise SystemExit("rollback cần --dump <file courserec_4114.dump>")
        rollback(a.dump)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
