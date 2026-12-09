"""Migration: bổ sung tập dữ liệu đánh giá CÂN BẰNG (data_Final_can_bang, Chương 4 báo cáo) vào ứng dụng – CHỈ THÊM.

    python -m scripts.migrate_balanced make-data   # tạo DATA_DIR mới ../../data_app_can_bang (không đụng DB)
    python -m scripts.migrate_balanced status
    python -m scripts.migrate_balanced apply       # sao lưu DB → thêm khóa Udemy, người học, hồ sơ, lượt học (1 giao dịch)

data_Final_can_bang = 178 khóa Coursera (giữ nguyên) + 100 khóa Udemy độc lập; 14.237 người Coursera (giữ nguyên) +
6.307 người Udemy; lượt học 47.907/14.237/14.237 cũ + 8.724/6.307/6.307 mới (gồm 4.318 lượt Udemy đã gộp vào khóa
Coursera trùng nội dung). Không đổi bất kỳ hồ sơ / lượt học cũ nào (đã kiểm tra: mọi dòng cũ có mặt nguyên vẹn).

Thứ tự catalog mới (vector_index): 0–177 khóa Coursera cũ · 178–277 khóa Udemy · 278–4.113 khóa phổ biến (trước đây
178–4.013). Lý do: BPR-MF / NCF chỉ có vector cho n_cf khóa ĐẦU catalog (engine.n_cf) – huấn luyện trên 278 khóa của
tập cân bằng thì 278 khóa đó phải đứng đầu. Mọi bảng khác tham chiếu courses.id, không tham chiếu vector_index.

Sau `apply` (mô hình lai đang hoạt động không còn khớp catalog → API gợi ý báo 503 tới khi xong bước 3;
             phiên bản đó vẫn để is_active vì extend_hybrid_catalog cần một phiên bản nguồn):
  1. DATA_DIR=../../data_app_can_bang trong .env; python -m scripts.build_artifacts   (bge-m3 cho 100 khóa Udemy)
     – chạy TRƯỚC apply vì apply cần course_ids.json theo thứ tự mới.
  2. python -m scripts.build_hybrid --data ../../data_Final_can_bang --no-publish
  3. python -m scripts.extend_hybrid_catalog --from-build logs/hybrid_eval_<ts>.pkl --mmr 0.5
Hoàn tác: pg_restore bản sao lưu backups/balanced_<ts>/courserec_before.dump, chép lại artifacts/ đã sao lưu cùng chỗ,
DATA_DIR=../../data_app_4k.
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

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sqlalchemy import func, insert, select, text, update  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db import models as M  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from recsys import artifacts as A  # noqa: E402
from recsys import config as RC  # noqa: E402
from recsys.components import profile_text  # noqa: E402
from recsys.text import split_list  # noqa: E402
from scripts.import_data import chunks, course_row, nz  # noqa: E402

log = logging.getLogger("migrate_balanced")
DATN = ROOT.parents[1]
SRC_BAL = DATN / "data_Final_can_bang"
SRC_4K = DATN / "data_app_4k"
OUT = DATN / "data_app_can_bang"
N_OLD = 178


def make_data() -> None:
    """data_app_can_bang = khoa_hoc (178 cũ + 100 Udemy + 3.836 phổ biến) + người học / lượt học của tập cân bằng."""
    kb = pd.read_csv(SRC_BAL / "khoa_hoc.csv", low_memory=False)
    k4 = pd.read_csv(SRC_4K / "khoa_hoc.csv", low_memory=False)
    if kb.courseId.iloc[:N_OLD].tolist() != k4.courseId.iloc[:N_OLD].tolist():
        raise SystemExit("178 khóa đầu của hai bộ dữ liệu khác nhau")
    if set(kb.courseId.iloc[N_OLD:]) & set(k4.courseId):
        raise SystemExit("Khóa Udemy trùng mã với catalog 4k")
    k4["nen_tang"] = "coursera"
    out = pd.concat([k4.iloc[:N_OLD], kb.iloc[N_OLD:][k4.columns], k4.iloc[N_OLD:]], ignore_index=True)
    OUT.mkdir(exist_ok=True)
    out.to_csv(OUT / "khoa_hoc.csv", index=False)
    for f in ("nguoi_hoc.csv", "train.csv", "val.csv", "test.csv", "spec_order.csv", "nganh_cip.json", "mo_ta_nghe.json"):
        shutil.copy2(SRC_BAL / f, OUT / f)
    log.info("Đã tạo %s: %d khóa (%d Coursera cũ + %d Udemy + %d phổ biến)", OUT, len(out), N_OLD, len(kb) - N_OLD,
             len(k4) - N_OLD)


def backup() -> Path:
    s = get_settings()
    d = ROOT / "backups" / f"balanced_{datetime.now():%Y%m%d_%H%M%S}"
    d.mkdir(parents=True)
    pg = Path(r"C:\Program Files\PostgreSQL\17\bin\pg_dump.exe")
    env = {**os.environ, "PGPASSWORD": s.db_password or ""}
    subprocess.run([str(pg), "-h", s.db_host, "-p", str(s.db_port), "-U", s.db_user, "-d", s.db_name, "-Fc",
                    "-f", str(d / "courserec_before.dump")], check=True, env=env)
    shutil.copytree(s.artifacts_dir, d / "artifacts", ignore=shutil.ignore_patterns("hybrid"))
    log.info("Sao lưu DB + artifacts → %s", d)
    return d


def status() -> dict:
    s = get_settings()
    with SessionLocal() as db:
        return {"data_dir": str(s.data_dir),
                "courses": db.scalar(select(func.count()).select_from(M.Course)),
                "udemy_courses": db.scalar(select(func.count()).select_from(M.Course).where(M.Course.course_key.like("udemy_%"))),
                "dataset_users": db.scalar(select(func.count()).select_from(M.User).where(M.User.is_dataset_user)),
                "dataset_interactions": db.scalar(select(func.count()).select_from(M.Interaction)
                                                  .where(M.Interaction.source == "dataset")),
                "active_hybrid": db.scalar(select(M.RecModelVersion.version).where(M.RecModelVersion.is_active))}


def _status_of(v) -> str:
    """hoan_thanh: 1 → completed, 0 → in_progress; trống (Udemy không có cờ hoàn thành) → completed (mỗi review = 1
    lượt học, Mục 1.1 báo cáo)."""
    return "in_progress" if pd.notna(v) and int(v) == 0 else "completed"


def apply() -> None:
    s = get_settings()
    if Path(s.data_dir).resolve() != OUT.resolve():
        raise SystemExit(f"Đặt DATA_DIR=../../data_app_can_bang trong .env (hiện: {s.data_dir})")
    k = pd.read_csv(OUT / "khoa_hoc.csv", low_memory=False)
    art = A.load(s.artifacts_dir)
    if k.courseId.tolist() != art.course_ids:
        raise SystemExit("artifacts/course_ids.json khác thứ tự khoa_hoc.csv – chạy python -m scripts.build_artifacts")
    n_new = int(k.courseId.str.startswith("udemy_").sum())
    hs = pd.read_csv(OUT / "nguoi_hoc.csv")
    splits = {sp: pd.read_csv(OUT / f"{sp}.csv") for sp in ("train", "val", "test")}

    with SessionLocal() as db:
        cur = db.execute(select(M.Course.vector_index, M.Course.course_key).order_by(M.Course.vector_index)).all()
        if any(key.startswith("udemy_") for _, key in cur):
            raise SystemExit("DB đã có khóa Udemy – migration đã chạy")
        expect = k.courseId[~k.courseId.str.startswith("udemy_")].tolist()
        if [key for _, key in cur] != expect or [vi for vi, _ in cur] != list(range(len(cur))):
            raise SystemExit("Thứ tự khóa trong DB khác data_app_4k – dừng")
    bk = backup()

    with SessionLocal() as db:
        # ------------------------------------------------ 1. dời vector_index 178.. → 278.. (2 bước, tránh trùng unique)
        db.execute(update(M.Course).where(M.Course.vector_index >= N_OLD)
                   .values(vector_index=M.Course.vector_index + 1_000_000))
        db.execute(update(M.Course).where(M.Course.vector_index >= 1_000_000)
                   .values(vector_index=M.Course.vector_index - 1_000_000 + n_new))
        # ------------------------------------------------ 2. khóa Udemy (vector_index 178..277)
        new = k.iloc[N_OLD:N_OLD + n_new]
        assert new.courseId.str.startswith("udemy_").all()
        used = set(db.scalars(select(M.Course.slug)))
        crow = []
        for i, r in new.iterrows():
            row = course_row(r, int(i))
            if row["slug"] in used:                 # slug Udemy trùng slug Coursera (vd. relational-database-design)
                row["slug"] = f"{row['slug']}-udemy"
            used.add(row["slug"])
            crow.append(row)
        db.execute(insert(M.Course), crow)
        cmap = dict(db.execute(select(M.Course.course_key, M.Course.id)).all())
        have = set(db.scalars(select(M.Skill.name)))
        names = sorted({x for col in ("ky_nang_dat_duoc", "yeu_cau_dau_vao") for v in new[col] for x in split_list(nz(v))} - have)
        if names:
            db.execute(insert(M.Skill), [{"name": x} for x in names])
        smap = dict(db.execute(select(M.Skill.name, M.Skill.id)).all())
        cs, cc = set(), set()
        for _, r in new.iterrows():
            for col, kind in (("ky_nang_dat_duoc", "gained"), ("yeu_cau_dau_vao", "required")):
                for x in split_list(nz(r[col])):
                    cs.add((cmap[r.courseId], smap[x], kind))
            for col, kind in (("linh_vuc", "domain"), ("linh_vuc_con", "subdomain")):
                for x in split_list(nz(r[col])):
                    cc.add((cmap[r.courseId], kind, x))
        db.execute(insert(M.CourseSkill), [dict(course_id=c, skill_id=s_, kind=kd) for c, s_, kd in cs])
        db.execute(insert(M.CourseCategory), [dict(course_id=c, kind=kd, name=n) for c, kd, n in cc])
        emb_sha = art.manifest["sha256"]["emb"]
        pos = {cid: j for j, cid in enumerate(art.course_ids)}
        db.execute(insert(M.CourseEmbedding), [
            dict(course_id=cmap[cid], model_name=RC.EMBED_MODEL, dim=int(art.E.shape[1]), vector=art.E[pos[cid]],
                 norm=float(np.linalg.norm(art.E[pos[cid]])), artifact_sha256=emb_sha) for cid in new.courseId])
        db.execute(update(M.CourseEmbedding).where(M.CourseEmbedding.model_name == RC.EMBED_MODEL)
                   .values(artifact_sha256=emb_sha))
        db.flush()
        chk = db.execute(select(M.Course.course_key).order_by(M.Course.vector_index)).scalars().all()
        if chk != k.courseId.tolist():
            raise SystemExit("Thứ tự vector_index sau khi thêm khác khoa_hoc.csv – hủy giao dịch")

        # ------------------------------------------------ 3. người học mới + hồ sơ
        old_users = set(db.scalars(select(M.User.dataset_user_id).where(M.User.is_dataset_user)))
        hn = hs[~hs.userId.isin(old_users)]
        demo_hash = hash_password(s.demo_password)
        urows = [dict(email=f"learner{int(u)}@dataset.local", password_hash=demo_hash, full_name=f"Người học #{int(u)}",
                      role="user", is_active=True, is_dataset_user=True, dataset_user_id=int(u)) for u in hn.userId]
        for ch in chunks(urows):
            db.execute(insert(M.User), ch)
        umap = dict(db.execute(select(M.User.dataset_user_id, M.User.id).where(M.User.is_dataset_user)).all())
        prows = []
        for r in hn.itertuples():
            f, it, cg = nz(r.nganh), nz(r.so_thich), nz(r.muc_tieu_nghe_nghiep)
            prows.append(dict(user_id=umap[int(r.userId)], field_of_study=f, interests=it, career_goal=cg,
                              profile_text=profile_text(f, it, cg) or None, onboarding_completed=True))
        for ch in chunks(prows):
            db.execute(insert(M.LearnerProfile), ch)

        # ------------------------------------------------ 4. lượt học mới (chỉ của người mới – dòng cũ đã có nguyên vẹn)
        new_ids = set(int(u) for u in hn.userId)
        n_int = 0
        for sp, d in splits.items():
            d = d[d.userId.isin(new_ids)]
            irows = [dict(user_id=umap[int(r.userId)], course_id=cmap[r.courseId], status=_status_of(r.hoan_thanh),
                          rating=int(round(float(r.rating))), interaction_date=pd.Timestamp(r.ngay).date(),
                          source="dataset", dataset_split=sp) for r in d.itertuples()]
            for ch in chunks(irows):
                db.execute(insert(M.Interaction), ch)
            n_int += len(irows)
        # GIỮ phiên bản lai đang hoạt động: engine tự báo "chưa sẵn sàng" (số khóa DB ≠ catalog của mô hình) cho tới khi
        # extend_hybrid_catalog xuất bản phiên bản mới – script đó cần một phiên bản nguồn đang hoạt động.
        db.commit()
        log.info("Đã thêm %d khóa Udemy (vector_index %d..%d), %d kỹ năng mới, %d người học, %d lượt học",
                 n_new, N_OLD, N_OLD + n_new - 1, len(names), len(urows), n_int)
    from scripts.migrate_taxonomy import backfill
    backfill()
    log.info("Xong. Bản sao lưu: %s", bk)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["make-data", "status", "apply"])
    a = ap.parse_args()
    if a.action == "make-data":
        make_data()
        return
    if a.action == "apply":
        apply()
    print(json.dumps(status(), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
