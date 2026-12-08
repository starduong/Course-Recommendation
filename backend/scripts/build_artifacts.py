"""Tạo artifact embedding khóa học từ data_Final: thứ tự khóa học + embedding bge-m3 (có thể chạy lại).

    python -m scripts.build_artifacts                       # tái dùng vector của khóa đã có, chỉ mã hóa khóa mới
    python -m scripts.build_artifacts --emb-from file.npy   # dùng embedding có sẵn (vd. cache từ Colab)

- Thư mục dữ liệu mặc định = DATA_DIR trong .env (app/core/config.py).
- Gia tăng: khóa đã có trong course_ids.json + embedding cũ được giữ nguyên vector (theo courseId); chỉ khóa mới được
  mã hóa (lưu tạm từng phần vào <out>/_emb_partial.npz để chạy tiếp nếu bị ngắt).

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

from app.core.config import get_settings  # noqa: E402
from recsys import config as C  # noqa: E402
from recsys.artifacts import FILES, LOADED, sha256  # noqa: E402
from recsys.encoder import TextEncoder  # noqa: E402

log = logging.getLogger("build_artifacts")


def incremental_embeddings(out: Path, ids: list[str], texts: list[str], batch: int = 16) -> np.ndarray:
    """Giữ vector của courseId đã có trong artifact cũ; mã hóa phần còn lại theo lô, lưu tạm để chạy tiếp được."""
    have: dict[str, np.ndarray] = {}
    old_ids, old_emb = out / FILES["course_ids"], out / FILES["emb"]
    if old_ids.exists() and old_emb.exists():
        E0 = np.load(old_emb).astype(np.float32)
        ids0 = json.loads(old_ids.read_text(encoding="utf-8"))
        if E0.shape == (len(ids0), C.EMBED_DIM):
            have = dict(zip(ids0, E0))
    part = out / "_emb_partial.npz"
    if part.exists():
        z = np.load(part, allow_pickle=False)
        have.update(dict(zip(z["ids"].tolist(), z["E"])))
    todo = [j for j, cid in enumerate(ids) if cid not in have]
    log.info("Tái dùng %d vector, cần mã hóa %d khóa", len(ids) - len(todo), len(todo))
    if todo:
        enc, t0, new_ids, new_E = TextEncoder(), time.time(), [], []
        for a in range(0, len(todo), batch * 8):
            js = todo[a:a + batch * 8]
            V = enc.encode([texts[j] for j in js], batch_size=batch)
            new_ids += [ids[j] for j in js]
            new_E.append(V)
            prev = dict(np.load(part)) if part.exists() else {"ids": np.array([], dtype=str), "E": np.zeros((0, C.EMBED_DIM), np.float32)}
            np.savez(part, ids=np.r_[prev["ids"], np.array([ids[j] for j in js])], E=np.vstack([prev["E"], V]))
            done = a + len(js)
            log.info("  %d/%d khóa (%.0fs, còn ~%.0f phút)", done, len(todo), time.time() - t0,
                     (time.time() - t0) / done * (len(todo) - done) / 60)
        have.update(dict(zip(new_ids, np.vstack(new_E))))
    E = np.stack([have[cid] for cid in ids]).astype(np.float32)
    if part.exists():
        part.unlink()
    return E


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(get_settings().data_dir))
    ap.add_argument("--out", default=str(ROOT / "artifacts"))
    ap.add_argument("--emb-from", default=None, help="file .npy (n_khóa × 1024) theo đúng thứ tự khoa_hoc.csv")
    a = ap.parse_args()
    data, out = Path(a.data), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    k = pd.read_csv(data / "khoa_hoc.csv", low_memory=False)
    assert k.courseId.is_unique, "courseId bị trùng"
    ids = k.courseId.tolist()
    texts = k.van_ban.fillna("").tolist()
    log.info("%d khóa học", len(ids))

    emb_path = out / FILES["emb"]
    t0 = time.time()
    if a.emb_from:
        E = np.load(a.emb_from).astype(np.float32)
        log.info("Dùng embedding có sẵn %s %s", a.emb_from, E.shape)
    else:
        E = incremental_embeddings(out, ids, texts)
        log.info("Embedding %s sẵn sàng (%.0fs)", E.shape, time.time() - t0)
    assert E.shape == (len(ids), C.EMBED_DIM), E.shape
    assert np.isfinite(E).all()
    E = E.astype(np.float32)
    if np.abs(np.linalg.norm(E, axis=1) - 1).max() > 1e-6:      # chỉ chuẩn hóa khi cần: tránh đổi bit của vector đã đúng
        E = (E / np.linalg.norm(E, axis=1, keepdims=True).clip(1e-9)).astype(np.float32)
    if not emb_path.exists() or not np.array_equal(np.load(emb_path), E):
        np.save(emb_path, E)

    (out / FILES["course_ids"]).write_text(json.dumps(ids), encoding="utf-8")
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
