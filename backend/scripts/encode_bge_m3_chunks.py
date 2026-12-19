"""Mã hóa BGE-M3 (dense, CLS chuẩn hóa L2 – như m3_encode của BaoCao54_Final_can_bang.ipynb, cắt 2.048 token) cho mọi
chunk khóa học trong DB (course_chunks) + văn bản chunk hồ sơ của tài khoản dataset → bộ nhớ đệm theo sha1 văn bản.

    python -m scripts.encode_bge_m3_chunks            # chạy tiếp từ bộ đệm (có thể ngắt / chạy lại)

Bộ đệm: artifacts/cache/bge_m3_chunks.npz (keys = sha1, vecs = n × 1024). build_hybrid / extend_hybrid_catalog đọc bộ
đệm này trước khi mã hóa, nên bước mã hóa dài (CPU) chỉ chạy một lần.
"""
from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402

from app.db import models as M  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from recsys.hybrid.encoder import semantic_encoder, sha1  # noqa: E402

log = logging.getLogger("encode_bge_m3_chunks")


def main() -> None:
    with SessionLocal() as db:
        texts = [t for (t,) in db.execute(select(M.CourseChunk.content)) if t]
        from app.services.hybrid_service import dataset_profile_chunks
        for ch in dataset_profile_chunks(db).values():
            texts += [t for t in ch.values() if t]
    uniq = list(dict.fromkeys(texts))
    cache = semantic_encoder.cache()
    todo = [t for t in uniq if sha1(t) not in cache]
    todo.sort(key=len)
    log.info("%d văn bản khác nhau, đã có %d, cần mã hóa %d", len(uniq), len(uniq) - len(todo), len(todo))
    t0, step = time.time(), 256
    for a in range(0, len(todo), step):
        semantic_encoder.encode(todo[a:a + step])          # encode() tự ghi vào bộ đệm
        semantic_encoder.save_cache()
        done = a + len(todo[a:a + step])
        el = time.time() - t0
        log.info("  %d/%d (%.0f%%) – %.1f phút, ước còn %.1f phút", done, len(todo), 100 * done / len(todo), el / 60,
                 el / done * (len(todo) - done) / 60)
    log.info("Xong: %d vector trong bộ đệm", len(semantic_encoder.cache()))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
