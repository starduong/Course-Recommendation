"""Migration: mở rộng catalog khóa học theo DATA_DIR (178 → 4.014 khóa, 07/12/2026) – CHỈ THÊM, không xóa dữ liệu.

    python -m scripts.migrate_catalog status
    python -m scripts.migrate_catalog apply      # thêm khóa mới + kỹ năng + lĩnh vực + vector bge-m3 (1 giao dịch)

Điều kiện (kiểm tra trước khi ghi, sai → dừng, không đổi gì):
  - khoa_hoc.csv của DATA_DIR bắt đầu bằng ĐÚNG các khóa đang có trong DB theo vector_index (0..n-1, cùng courseId);
  - artifacts/course_ids.json = thứ tự khoa_hoc.csv (chạy `python -m scripts.build_artifacts` trước).
Khóa đang có giữ nguyên id, vector_index, nội dung → người dùng, lượt học, khóa đã lưu, lịch sử gợi ý không đổi.

Sau `apply`: chạy `python -m scripts.extend_hybrid_catalog` để mô hình lai phục vụ đủ catalog mới (trước khi chạy
lệnh đó, engine lai báo "chưa sẵn sàng" vì số khóa trong DB khác mô hình đang hoạt động).

Hoàn tác: khôi phục bản sao lưu tạo trước khi migrate (backups/catalog4k_<thời điểm>/):
    pg_restore -h localhost -U postgres -d courserec --clean --if-exists backups\\catalog4k_...\\courserec_before.dump
    và chép lại course_ids.json, course_emb_bge-m3_firstp.npy, manifest.json vào artifacts/; DATA_DIR=../../data_Final.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sqlalchemy import func, insert, select, text, update  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db import models as M  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from recsys import artifacts as A  # noqa: E402
from recsys import config as RC  # noqa: E402
from recsys.text import split_list  # noqa: E402
from scripts.import_data import course_row, nz  # noqa: E402

log = logging.getLogger("migrate_catalog")


def status() -> dict:
    s = get_settings()
    with SessionLocal() as db:
        n_db = db.scalar(select(func.count()).select_from(M.Course))
        n_emb = db.scalar(select(func.count()).select_from(M.CourseEmbedding))
        mv = db.scalar(select(M.RecModelVersion).where(M.RecModelVersion.is_active))
        n_csv = len(pd.read_csv(Path(s.data_dir) / "khoa_hoc.csv", usecols=["courseId"]))
        size = db.execute(text("SELECT pg_size_pretty(pg_database_size(current_database()))")).scalar()
    return {"data_dir": str(s.data_dir), "courses_csv": n_csv, "courses_db": n_db, "course_embeddings": n_emb,
            "active_hybrid": mv.version if mv else None,
            "hybrid_items": (mv.config.get("catalog", {}).get("n_items") if mv else None), "db_size": size}


def apply() -> None:
    s = get_settings()
    k = pd.read_csv(Path(s.data_dir) / "khoa_hoc.csv", low_memory=False)
    art = A.load(s.artifacts_dir)
    if k.courseId.tolist() != art.course_ids:
        raise SystemExit("artifacts/course_ids.json khác thứ tự khoa_hoc.csv – chạy python -m scripts.build_artifacts")
    with SessionLocal() as db:
        cur = db.execute(select(M.Course.vector_index, M.Course.course_key).order_by(M.Course.vector_index)).all()
        n0 = len(cur)
        if [vi for vi, _ in cur] != list(range(n0)):
            raise SystemExit("vector_index trong DB không liên tục 0..n-1")
        if k.courseId.iloc[:n0].tolist() != [key for _, key in cur]:
            raise SystemExit("khoa_hoc.csv không bắt đầu bằng đúng các khóa đang có trong DB (theo vector_index)")
        if n0 == len(k):
            log.info("DB đã có đủ %d khóa – không có gì để thêm", n0)
            return
        # vector bge-m3 của khóa cũ phải trùng artifact mới (artifact tái dùng vector cũ)
        old = {cid: np.asarray(v, np.float32) for cid, v in db.execute(
            select(M.Course.course_key, M.CourseEmbedding.vector).join(M.CourseEmbedding, M.CourseEmbedding.course_id == M.Course.id)
            .where(M.CourseEmbedding.model_name == RC.EMBED_MODEL))}
        diff = max((float(np.abs(old[c] - art.E[j]).max()) for j, c in enumerate(art.course_ids[:n0]) if c in old), default=0.0)
        if diff > 1e-6:
            raise SystemExit(f"Vector bge-m3 của khóa cũ khác artifact (lệch {diff:.2e}) – artifact không tái dùng đúng vector cũ")

        new = k.iloc[n0:]
        db.execute(insert(M.Course), [course_row(r, int(i)) for i, r in new.iterrows()])
        cmap = dict(db.execute(select(M.Course.course_key, M.Course.id).where(M.Course.vector_index >= n0)).all())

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
        erows = [dict(course_id=cmap[cid], model_name=RC.EMBED_MODEL, dim=int(art.E.shape[1]), vector=art.E[j],
                      norm=float(np.linalg.norm(art.E[j])), artifact_sha256=emb_sha)
                 for j, cid in enumerate(art.course_ids) if j >= n0]
        for a in range(0, len(erows), 1000):
            db.execute(insert(M.CourseEmbedding), erows[a:a + 1000])
        db.execute(update(M.CourseEmbedding).where(M.CourseEmbedding.model_name == RC.EMBED_MODEL)
                   .values(artifact_sha256=emb_sha))
        info = json.dumps(art.manifest.get("embedding"), ensure_ascii=False)
        reg = db.scalar(select(M.ModelRegistry).where(M.ModelRegistry.name == "emb", M.ModelRegistry.version == art.manifest["version"]))
        if reg is None:
            db.add(M.ModelRegistry(name="emb", version=art.manifest["version"], file_name=A.FILES["emb"], sha256=emb_sha, info=info))
        else:
            reg.sha256, reg.info = emb_sha, info
        db.commit()
        log.info("Đã thêm %d khóa (vector_index %d..%d), %d kỹ năng mới, %d liên kết kỹ năng, %d lĩnh vực, %d vector bge-m3",
                 len(new), n0, len(k) - 1, len(names), len(cs), len(cc), len(erows))
    # Không tạo chỉ mục HNSW cho course_embeddings: 4.014 × 1024 quét chính xác vẫn vài ms, còn ANN có thể lệch Top-K.


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["status", "apply"])
    a = ap.parse_args()
    if a.action == "apply":
        apply()
    print(json.dumps(status(), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
