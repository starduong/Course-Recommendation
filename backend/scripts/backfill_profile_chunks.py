"""Nạp sẵn chunk hồ sơ + vector BGE-M3 cho MỌI người học (thay vì tạo dần lúc người học mở trang gợi ý).

    python -m scripts.backfill_profile_chunks --dry-run
    python -m scripts.backfill_profile_chunks

Văn bản chunk dựng bằng đúng hàm phục vụ (hybrid_service._chunks_of), ghi bằng cùng quy tắc với sync_profile_chunks:
  - learner_profile_chunks: upsert theo (user_id, chunk_key); xóa chunk không còn trong hồ sơ;
  - learner_profile_chunk_embeddings: upsert vector của mô hình C.SEM_MODEL (BAAI/bge-m3), lấy từ bộ đệm
    artifacts/cache/bge_m3_chunks.npz (scripts/encode_bge_m3_chunks.py) – văn bản chưa có thì mã hóa thêm.
Chỉ thêm / cập nhật; vector của mô hình khác (e5 cũ) giữ nguyên. Cần dòng embedding_models của bge-m3 (tạo bởi
extend_hybrid_catalog) – chưa có thì script tạo.
"""
from __future__ import annotations

import argparse
import hashlib
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import delete, func, select, text as sql_text, tuple_  # noqa: E402
from sqlalchemy.dialects.postgresql import insert  # noqa: E402

from app.db import models as M  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.hybrid_service import PROFILE_SQL, _chunks_of  # noqa: E402
from recsys.hybrid import config as C  # noqa: E402

log = logging.getLogger("backfill_profile_chunks")
BATCH = 2000


def sha1(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    from recsys.hybrid.encoder import semantic_encoder
    with SessionLocal() as db:
        rows = db.execute(sql_text(PROFILE_SQL.format(where="TRUE"))).all()
        chunks = {int(r.user_id): _chunks_of(r) for r in rows}
        texts = sorted({t for ch, _ in chunks.values() for t in ch.values()})
        cache = semantic_encoder.cache()
        miss = [t for t in texts if sha1(t) not in cache]
        n_chunks = sum(len(ch) for ch, _ in chunks.values())
        log.info("%d hồ sơ, %d chunk, %d văn bản khác nhau, %d chưa có trong bộ đệm BGE-M3",
                 len(chunks), n_chunks, len(texts), len(miss))
        if a.dry_run:
            log.info("--dry-run: không ghi DB")
            return
        for b0 in range(0, len(miss), 64):
            semantic_encoder.encode(miss[b0:b0 + 64])
        if miss:
            semantic_encoder.save_cache()
        vec = dict(zip(texts, semantic_encoder.encode(texts)))

        em = db.scalar(select(M.EmbeddingModel).where(M.EmbeddingModel.name == C.SEM_MODEL))
        if em is None:
            em = M.EmbeddingModel(name=C.SEM_MODEL, dim=C.SEM_DIM, text_prefix=C.SEM_PREFIX, max_tokens=C.SEM_MAX_LEN,
                                  normalized=True)
            db.add(em)
            db.flush()
        keep = {(u, k) for u, (ch, _) in chunks.items() for k in ch}
        cur = db.execute(select(M.LearnerProfileChunk.user_id, M.LearnerProfileChunk.chunk_key)).all()
        stale = [tuple(x) for x in cur if tuple(x) not in keep]
        if stale:
            db.execute(delete(M.LearnerProfileChunk).where(
                tuple_(M.LearnerProfileChunk.user_id, M.LearnerProfileChunk.chunk_key).in_(stale)))
        crow = [{"user_id": u, "chunk_key": k, "content": t, "content_sha1": sha1(t), "source": src[k]}
                for u, (ch, src) in chunks.items() for k, t in ch.items()]
        for b0 in range(0, len(crow), BATCH):
            st = insert(M.LearnerProfileChunk).values(crow[b0:b0 + BATCH])
            db.execute(st.on_conflict_do_update(index_elements=["user_id", "chunk_key"], set_={
                "content": st.excluded.content, "content_sha1": st.excluded.content_sha1, "source": st.excluded.source,
                "updated_at": func.timezone("UTC", func.now())}))
        erow = [{"user_id": r["user_id"], "chunk_key": r["chunk_key"], "model_id": em.id, "vector": vec[r["content"]],
                 "content_sha1": r["content_sha1"]} for r in crow]
        for b0 in range(0, len(erow), BATCH):
            st = insert(M.LearnerProfileChunkEmbedding).values(erow[b0:b0 + BATCH])
            db.execute(st.on_conflict_do_update(index_elements=["user_id", "chunk_key", "model_id"], set_={
                "vector": st.excluded.vector, "content_sha1": st.excluded.content_sha1,
                "created_at": func.timezone("UTC", func.now())}))
        db.commit()
        log.info("Đã ghi %d chunk hồ sơ (xóa %d chunk cũ), %d vector %s (%.1f phút)", len(crow), len(stale), len(erow),
                 C.SEM_MODEL, (time.time() - t0) / 60)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
