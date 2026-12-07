"""Artifact của chỉ mục tìm kiếm: thứ tự khóa học + embedding bge-m3 (kiểm sha256 theo manifest)."""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import config as C

log = logging.getLogger(__name__)

FILES = {"course_ids": "course_ids.json", "emb": "course_emb_bge-m3_firstp.npy", "manifest": "manifest.json"}
LOADED = ("course_ids", "emb")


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
    for key in LOADED:
        p = dir_ / FILES[key]
        if not p.exists():
            raise ArtifactError(f"Thiếu artifact {p.name}")
        if verify_hash and manifest.get("sha256", {}).get(key) != sha256(p):
            raise ArtifactError(f"Artifact {p.name} không khớp mã băm trong manifest (đã bị thay đổi?)")
    ids = json.loads((dir_ / FILES["course_ids"]).read_text(encoding="utf-8"))
    E = np.load(dir_ / FILES["emb"]).astype(np.float32)
    if E.shape != (len(ids), C.EMBED_DIM):
        raise ArtifactError(f"emb: kích thước {E.shape} khác {(len(ids), C.EMBED_DIM)}")
    if not np.isfinite(E).all():
        raise ArtifactError("emb: có giá trị NaN/Inf")
    if np.abs(np.linalg.norm(E, axis=1) - 1).max() > 1e-3:
        raise ArtifactError("Embedding khóa học chưa được chuẩn hóa L2")
    log.info("Đã nạp artifacts tìm kiếm %s: %d khóa", manifest.get("version"), len(ids))
    return Artifacts(ids, E, manifest)
