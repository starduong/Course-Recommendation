"""Import dữ liệu thực tế từ DATA_DIR (mặc định data_app_4k; trước 07/12/2026: data_Final) + artifacts vào PostgreSQL + pgvector (tái lập được).

    python -m scripts.import_data            # chỉ chạy khi DB còn trống
    python -m scripts.import_data --force    # xóa dữ liệu nghiệp vụ cũ rồi import lại

Nội dung: 4.014 khóa học (+ kỹ năng, lĩnh vực, embedding), 14.237 người học của bộ dữ liệu
(tài khoản demo, dùng chung DEMO_PASSWORD), hồ sơ 3 trường, 76.381 lượt học, tài khoản admin,
model registry.
"""
from __future__ import annotations

import argparse
import html
import json
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sqlalchemy import delete, func, insert, select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db import models as M  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from recsys import artifacts as A  # noqa: E402
from recsys import config as RC  # noqa: E402
from recsys.components import profile_text  # noqa: E402
from recsys.text import split_list  # noqa: E402

log = logging.getLogger("import_data")


def nz(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, str):
        v = html.unescape(v).strip()
        return v or None
    return v


def _int(v):
    return int(v) if pd.notna(v) else None


def _float(v):
    return float(v) if pd.notna(v) else None


def course_row(r, vector_index: int) -> dict:
    """Một dòng khoa_hoc.csv → bản ghi courses (dùng chung với scripts/migrate_catalog.py)."""
    return dict(
        course_key=r.courseId, vector_index=vector_index, slug=r.slug, title=nz(r.ten), description=nz(r.mo_ta),
        content=nz(r.noi_dung), n_modules=_int(r.so_module), n_lessons=_int(r.so_bai),
        learning_objectives=nz(r.muc_tieu_hoc_tap), skills_text=nz(r.ky_nang_dat_duoc),
        required_skills_text=nz(r.yeu_cau_dau_vao), recommended_background=nz(r.nen_tang_khuyen_nghi),
        prerequisite_raw=nz(r.tien_quyet_goc), prerequisite_source=nz(r.nguon_tien_quyet), level=nz(r.cap_do),
        language=nz(r.ngon_ngu), domain=nz(r.linh_vuc), subdomain=nz(r.linh_vuc_con),
        specialization=nz(r.chuyen_nganh), series=nz(r.chuoi), series_order=_int(r.thu_tu_chuoi),
        selection_group=nz(r.nhom_chon), partner=nz(r.doi_tac), instructors=nz(r.giang_vien),
        duration_hours=_float(r.thoi_luong_gio), rating=_float(r.rating), rating_count=_int(r.so_luot_cham_sao),
        review_count=_int(r.so_review_co_chu), enrollment_count=_int(r.so_dang_ky),
        learners_in_data=int(r.so_nguoi_hoc_trong_du_lieu), in_specialization=bool(r.thuoc_chuyen_nganh),
        embedding_text=nz(r.van_ban))


def chunks(rows, n=5000):
    for a in range(0, len(rows), n):
        yield rows[a:a + n]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    s = get_settings()
    data = Path(s.data_dir)
    art = A.load(s.artifacts_dir)
    t0 = time.time()

    with SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(M.Course)):
            if not a.force:
                log.error("DB đã có dữ liệu. Dùng --force để import lại.")
                sys.exit(1)
            for tbl in (M.RecommendationItem, M.RecommendationRun, M.ActivityLog, M.SavedCourse,
                        M.Interaction, M.ProfileSkill, M.LearnerProfile, M.User, M.CourseEmbedding,
                        M.CourseCategory, M.CourseSkill, M.Skill, M.Course, M.ModelRegistry):
                db.execute(delete(tbl))
            db.commit()
            log.warning("Đã xóa dữ liệu cũ")

        # ---------------------------------------------------------------- khóa học
        k = pd.read_csv(data / "khoa_hoc.csv", low_memory=False)
        assert k.courseId.tolist() == art.course_ids, "Thứ tự khoa_hoc.csv khác artifact – hãy build lại artifacts"
        rows = [course_row(r, int(i)) for i, r in k.iterrows()]
        db.execute(insert(M.Course), rows)
        cmap = dict(db.execute(select(M.Course.course_key, M.Course.id)).all())

        skills = sorted({x for col in ("ky_nang_dat_duoc", "yeu_cau_dau_vao") for v in k[col] for x in split_list(nz(v))})
        db.execute(insert(M.Skill), [{"name": x} for x in skills])
        smap = dict(db.execute(select(M.Skill.name, M.Skill.id)).all())
        cs, cc = set(), set()
        for _, r in k.iterrows():
            for col, kind in (("ky_nang_dat_duoc", "gained"), ("yeu_cau_dau_vao", "required")):
                for x in split_list(nz(r[col])):
                    cs.add((cmap[r.courseId], smap[x], kind))
            for col, kind in (("linh_vuc", "domain"), ("linh_vuc_con", "subdomain")):
                for x in split_list(nz(r[col])):
                    cc.add((cmap[r.courseId], kind, x))
        db.execute(insert(M.CourseSkill), [dict(course_id=c, skill_id=s_, kind=kd) for c, s_, kd in cs])
        db.execute(insert(M.CourseCategory), [dict(course_id=c, kind=kd, name=n) for c, kd, n in cc])
        emb_sha = art.manifest["sha256"]["emb"]
        db.execute(insert(M.CourseEmbedding), [
            dict(course_id=cmap[cid], model_name=RC.EMBED_MODEL, dim=int(art.E.shape[1]),
                 vector=art.E[j].astype(np.float32), norm=float(np.linalg.norm(art.E[j])), artifact_sha256=emb_sha)
            for j, cid in enumerate(art.course_ids)])
        db.commit()
        log.info("Khóa học: %d | kỹ năng: %d | liên kết kỹ năng: %d | lĩnh vực: %d", len(rows), len(skills), len(cs), len(cc))

        # ---------------------------------------------------------------- người dùng
        db.add(M.User(email=s.admin_email.lower(), password_hash=hash_password(s.admin_password),
                      full_name="Quản trị viên", role="admin"))
        db.commit()
        hs = pd.read_csv(data / "nguoi_hoc.csv")
        demo_hash = hash_password(s.demo_password)
        urows = [dict(email=f"learner{int(u)}@dataset.local", password_hash=demo_hash, full_name=f"Người học #{int(u)}",
                      role="user", is_active=True, is_dataset_user=True, dataset_user_id=int(u)) for u in hs.userId]
        for ch in chunks(urows):
            db.execute(insert(M.User), ch)
        db.commit()
        umap = dict(db.execute(select(M.User.dataset_user_id, M.User.id).where(M.User.is_dataset_user)).all())
        prows = []
        for r in hs.itertuples():
            f, it, cg = nz(r.nganh), nz(r.so_thich), nz(r.muc_tieu_nghe_nghiep)
            prows.append(dict(user_id=umap[int(r.userId)], field_of_study=f, interests=it, career_goal=cg,
                              profile_text=profile_text(f, it, cg) or None, onboarding_completed=True))
        for ch in chunks(prows):
            db.execute(insert(M.LearnerProfile), ch)
        db.commit()
        log.info("Người học của bộ dữ liệu: %d", len(urows))

        # ---------------------------------------------------------------- lượt học
        n = 0
        for split in ("train", "val", "test"):
            d = pd.read_csv(data / f"{split}.csv")
            irows = [dict(user_id=umap[int(r.userId)], course_id=cmap[r.courseId],
                          status="completed" if int(r.hoan_thanh) == 1 else "in_progress", rating=int(r.rating),
                          interaction_date=pd.Timestamp(r.ngay).date(), source="dataset", dataset_split=split)
                     for r in d.itertuples()]
            for ch in chunks(irows):
                db.execute(insert(M.Interaction), ch)
            db.commit()
            n += len(irows)
        log.info("Lượt học: %d", n)

        # ---------------------------------------------------------------- model registry
        mf = art.manifest
        for key, info in (("emb", mf.get("embedding")),):
            if key in mf["sha256"]:
                db.add(M.ModelRegistry(name=key, version=mf["version"], file_name=A.FILES[key], sha256=mf["sha256"][key],
                                       info=json.dumps(info, ensure_ascii=False) if info else None))
        db.commit()
    engine.dispose()
    log.info("Hoàn tất import trong %.0fs", time.time() - t0)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
