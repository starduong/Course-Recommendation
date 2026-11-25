"""Tạo các artifact offline cho Recommendation Engine từ data_Final (có thể chạy lại để tái tạo).

    python -m scripts.build_artifacts                       # tạo tất cả
    python -m scripts.build_artifacts --emb-from file.npy   # dùng embedding có sẵn (vd. cache từ Colab)
    python -m scripts.build_artifacts --skip-ncf

Các bước giữ nguyên notebook Baseline_Final.ipynb:
- Embedding khóa: BAAI/bge-m3, văn bản `van_ban`, cắt 512 token (firstp), chuẩn hóa L2.
- G_bm25: k1=0.9, b=1.0, tách từ đơn + đôi, truy vấn đầy đủ.
- Chuyển tiếp & phổ biến: toàn bộ lượt học (train + val + test).
- NCF: NeuMF f=64, wd=0, 24 epoch trên toàn bộ cặp (người, khóa).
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
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from recsys import config as C  # noqa: E402
from recsys.artifacts import FILES, sha256  # noqa: E402
from recsys.components import bm25_course_matrix, transition_and_popularity  # noqa: E402
from recsys.encoder import TextEncoder  # noqa: E402
from recsys.ncf import train_ncf  # noqa: E402

log = logging.getLogger("build_artifacts")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT.parents[1] / "data_Final"))
    ap.add_argument("--out", default=str(ROOT / "artifacts"))
    ap.add_argument("--emb-from", default=None, help="file .npy (178 × 1024) theo đúng thứ tự khoa_hoc.csv")
    ap.add_argument("--skip-ncf", action="store_true")
    a = ap.parse_args()
    data, out = Path(a.data), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    k = pd.read_csv(data / "khoa_hoc.csv", low_memory=False)
    assert k.courseId.is_unique, "courseId bị trùng"
    ids = k.courseId.tolist()
    cid = pd.Series(np.arange(len(k)), index=k.courseId)
    texts = k.van_ban.fillna("").tolist()
    (out / FILES["course_ids"]).write_text(json.dumps(ids), encoding="utf-8")
    log.info("%d khóa học", len(ids))

    # 1. Embedding khóa học
    emb_path = out / FILES["emb"]
    t0 = time.time()
    if a.emb_from:
        E = np.load(a.emb_from).astype(np.float32)
        log.info("Dùng embedding có sẵn %s %s", a.emb_from, E.shape)
    elif emb_path.exists():
        E = np.load(emb_path)
        log.info("Giữ embedding đã tạo %s", E.shape)
    else:
        enc = TextEncoder()
        E = enc.encode(texts, batch_size=8)
        log.info("Đã mã hóa %d khóa bằng %s trong %.0fs", len(E), C.EMBED_MODEL, time.time() - t0)
    assert E.shape == (len(ids), C.EMBED_DIM), E.shape
    assert np.isfinite(E).all()
    E = (E / np.linalg.norm(E, axis=1, keepdims=True).clip(1e-9)).astype(np.float32)
    np.save(emb_path, E)

    # 2. BM25
    np.save(out / FILES["bm25"], bm25_course_matrix(texts))

    # 3. Chuyển tiếp & phổ biến
    parts = [pd.read_csv(data / f"{s}.csv") for s in ("train", "val", "test")]
    allh = pd.concat(parts)[["userId", "courseId", "ngay"]]
    users = np.sort(parts[2].userId.unique())          # như notebook: users = sort(test.userId)
    uid = pd.Series(np.arange(len(users)), index=users)
    allh["u"], allh["i"] = allh.userId.map(uid).values, allh.courseId.map(cid).values
    assert allh.i.notna().all() and allh.u.notna().all()
    P, pop = transition_and_popularity(allh, len(ids))
    np.save(out / FILES["transition"], P)
    np.save(out / FILES["popularity"], pop)
    log.info("Chuyển tiếp: %d cặp khác 0 | lượt học: %d", int((P > 0).sum()), len(allh))

    # 4. NCF
    hashes_keys = ["course_ids", "emb", "bm25", "transition", "popularity"]
    ncf_info = None
    if not a.skip_ncf:
        t0 = time.time()
        pairs = allh[["u", "i"]].drop_duplicates()
        torch.set_num_threads(max(1, torch.get_num_threads()))
        model = train_ncf(pairs.u.values.astype(np.int64), pairs.i.values.astype(np.int64), len(users), len(ids))
        torch.save(model.state_dict(), out / FILES["ncf"])
        (out / FILES["ncf_users"]).write_text(json.dumps({str(int(u)): int(j) for u, j in uid.items()}))
        ncf_info = {"factors": C.NCF_FACTORS, "weight_decay": C.NCF_WEIGHT_DECAY, "epochs": C.NCF_EPOCHS,
                    "n_users": int(len(users)), "n_pairs": int(len(pairs)), "train_seconds": round(time.time() - t0, 1)}
        hashes_keys += ["ncf", "ncf_users"]
        log.info("NCF xong trong %.0fs", time.time() - t0)
    elif (out / FILES["ncf"]).exists():
        old = json.loads((out / FILES["manifest"]).read_text(encoding="utf-8")) if (out / FILES["manifest"]).exists() else {}
        ncf_info = old.get("ncf")
        hashes_keys += ["ncf", "ncf_users"]

    manifest = {
        "version": C.ARTIFACT_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": {"dir": str(data), "khoa_hoc_sha256": sha256(data / "khoa_hoc.csv"),
                   "n_courses": len(ids), "n_interactions": int(len(allh)), "n_users": int(len(users))},
        "embedding": {"model": C.EMBED_MODEL, "dim": C.EMBED_DIM, "max_len": C.EMBED_MAX_LEN, "text": "van_ban",
                      "mode": "firstp", "from_file": a.emb_from},
        "bm25": {"k1": C.BM25_K1, "b": C.BM25_B, **{kk: (list(v) if isinstance(v, tuple) else v)
                                                     for kk, v in C.BM25_VECTORIZER.items()}},
        "ncf": ncf_info,
        "ensemble": {"name": C.ENSEMBLE.name, "weights": C.ENSEMBLE.weights},
        "sha256": {kk: sha256(out / FILES[kk]) for kk in hashes_keys},
    }
    (out / FILES["manifest"]).write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    log.info("Đã ghi manifest vào %s", out)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
