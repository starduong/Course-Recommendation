"""Tạo artifact embedding khóa học từ data_Final: thứ tự khóa học + embedding bge-m3 (có thể chạy lại).

    python -m scripts.build_artifacts                       # giữ embedding đã có nếu file tồn tại
    python -m scripts.build_artifacts --emb-from file.npy   # dùng embedding có sẵn (vd. cache từ Colab)

- Embedding khóa: BAAI/bge-m3, văn bản `van_ban`, cắt 512 token (firstp), chuẩn hóa L2 → mục "Similar courses"
  ở trang chi tiết khóa học (đồng bộ vào bảng course_embeddings bởi scripts/import_data.py).
- Mô hình gợi ý (lai CombSUM) dựng bằng scripts/build_hybrid.py, không dùng các artifact này.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from recsys import config as C  # noqa: E402
from recsys.artifacts import FILES, LOADED, sha256  # noqa: E402
from recsys.encoder import TextEncoder  # noqa: E402

log = logging.getLogger("build_artifacts")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT.parents[1] / "data_Final"))
    ap.add_argument("--out", default=str(ROOT / "artifacts"))
    ap.add_argument("--emb-from", default=None, help="file .npy (n_khóa × 1024) theo đúng thứ tự khoa_hoc.csv")
    a = ap.parse_args()
    data, out = Path(a.data), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    k = pd.read_csv(data / "khoa_hoc.csv", low_memory=False)
    assert k.courseId.is_unique, "courseId bị trùng"
    ids = k.courseId.tolist()
    texts = k.van_ban.fillna("").tolist()
    (out / FILES["course_ids"]).write_text(json.dumps(ids), encoding="utf-8")
    log.info("%d khóa học", len(ids))

    emb_path = out / FILES["emb"]
    t0 = time.time()
    if a.emb_from:
        E = np.load(a.emb_from).astype(np.float32)
        log.info("Dùng embedding có sẵn %s %s", a.emb_from, E.shape)
    elif emb_path.exists():
        E = np.load(emb_path)
        log.info("Giữ embedding đã tạo %s", E.shape)
    else:
        E = TextEncoder().encode(texts, batch_size=8)
        log.info("Đã mã hóa %d khóa bằng %s trong %.0fs", len(E), C.EMBED_MODEL, time.time() - t0)
    assert E.shape == (len(ids), C.EMBED_DIM), E.shape
    assert np.isfinite(E).all()
    E = E.astype(np.float32)
    if np.abs(np.linalg.norm(E, axis=1) - 1).max() > 1e-6:      # chỉ chuẩn hóa khi cần: tránh đổi bit của file đã đúng
        E = (E / np.linalg.norm(E, axis=1, keepdims=True).clip(1e-9)).astype(np.float32)
        np.save(emb_path, E)
    elif not emb_path.exists() or a.emb_from:
        np.save(emb_path, E)

    manifest = {
        "version": C.ARTIFACT_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "purpose": "embedding bge-m3 của khóa (Similar courses); gợi ý dùng mô hình lai (rec_model_versions)",
        "source": {"dir": str(data), "khoa_hoc_sha256": sha256(data / "khoa_hoc.csv"), "n_courses": len(ids)},
        "embedding": {"model": C.EMBED_MODEL, "dim": C.EMBED_DIM, "max_len": C.EMBED_MAX_LEN, "text": "van_ban",
                      "mode": "firstp", "from_file": a.emb_from},
        "sha256": {kk: sha256(out / FILES[kk]) for kk in LOADED},
    }
    (out / FILES["manifest"]).write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    log.info("Đã ghi manifest vào %s", out)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
