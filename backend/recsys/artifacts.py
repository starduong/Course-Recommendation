"""Lưu / nạp các artifact đã tính offline (embedding, ma trận BM25, chuyển tiếp, NCF...)."""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch

from . import config as C
from .ncf import NeuMF

log = logging.getLogger(__name__)

FILES = {
    "course_ids": "course_ids.json",
    "emb": "course_emb_bge-m3_firstp.npy",
    "bm25": "G_bm25.npy",
    "transition": "transition.npy",
    "popularity": "popularity.npy",
    "ncf": "ncf_neumf.pt",
    "ncf_users": "ncf_users.json",
    "manifest": "manifest.json",
}


class ArtifactError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class Artifacts:
    course_ids: list[str]
    E: np.ndarray            # khóa × 1024, đã chuẩn hóa L2
    G_bge: np.ndarray        # E·Eᵀ
    G_bm25: np.ndarray
    P_trans: np.ndarray
    pop: np.ndarray
    ncf: NeuMF | None
    ncf_users: dict[int, int]  # userId gốc của bộ dữ liệu → chỉ số trong NCF
    manifest: dict

    @property
    def n_items(self) -> int:
        return len(self.course_ids)


def load(dir_: Path, verify_hash: bool = True) -> Artifacts:
    dir_ = Path(dir_)
    mf_path = dir_ / FILES["manifest"]
    if not mf_path.exists():
        raise ArtifactError(f"Không tìm thấy {mf_path}. Hãy chạy scripts/build_artifacts.py")
    manifest = json.loads(mf_path.read_text(encoding="utf-8"))
    if verify_hash:
        for key, h in manifest.get("sha256", {}).items():
            p = dir_ / FILES[key]
            if not p.exists():
                raise ArtifactError(f"Thiếu artifact {p.name}")
            if sha256(p) != h:
                raise ArtifactError(f"Artifact {p.name} không khớp mã băm trong manifest (đã bị thay đổi?)")
    ids = json.loads((dir_ / FILES["course_ids"]).read_text(encoding="utf-8"))
    E = np.load(dir_ / FILES["emb"]).astype(np.float32)
    G_bm25 = np.load(dir_ / FILES["bm25"]).astype(np.float32)
    P = np.load(dir_ / FILES["transition"]).astype(np.float32)
    pop = np.load(dir_ / FILES["popularity"]).astype(np.float32)
    n = len(ids)
    for name, arr, shape in (("emb", E, (n, C.EMBED_DIM)), ("bm25", G_bm25, (n, n)), ("transition", P, (n, n)),
                             ("popularity", pop, (n,))):
        if arr.shape != shape:
            raise ArtifactError(f"{name}: kích thước {arr.shape} khác {shape}")
        if not np.isfinite(arr).all():
            raise ArtifactError(f"{name}: có giá trị NaN/Inf")
    norms = np.linalg.norm(E, axis=1)
    if np.abs(norms - 1).max() > 1e-3:
        raise ArtifactError("Embedding khóa học chưa được chuẩn hóa L2")

    ncf, ncf_users = None, {}
    if (dir_ / FILES["ncf"]).exists():
        ncf_users = {int(k): v for k, v in json.loads((dir_ / FILES["ncf_users"]).read_text()).items()}
        model = NeuMF(len(ncf_users), n, int(manifest["ncf"]["factors"]))
        model.load_state_dict(torch.load(dir_ / FILES["ncf"], map_location="cpu", weights_only=True))
        ncf = model.eval()
    else:
        log.warning("Không có mô hình NCF – thành phần NCF sẽ bằng 0")
    log.info("Đã nạp artifacts %s: %d khóa, NCF %d người", manifest.get("version"), n, len(ncf_users))
    return Artifacts(ids, E, (E @ E.T).astype(np.float32), G_bm25, P, pop, ncf, ncf_users, manifest)
