"""Bộ mã hóa ngữ nghĩa của lai: BAAI/bge-m3 (dense, 1.024 chiều) như BaoCao54_Final_can_bang.ipynb (hàm m3_encode):
vector CLS chuẩn hóa L2, cắt 2.048 token, không tiền tố. Văn bản rỗng → vector 0 (như notebook: E * has).

Mô hình SentenceTransformer dùng chung với bộ mã hóa bge-m3 của taxonomy / Similar courses (recsys/encoder.shared_model).
Bộ đệm theo sha1 văn bản (artifacts/cache/bge_m3_chunks.npz) để không phải mã hóa lại chunk khóa học trên CPU.
"""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from pathlib import Path

import numpy as np

from . import config as C

log = logging.getLogger(__name__)


def sha1(t: str) -> str:
    return hashlib.sha1(t.encode("utf-8")).hexdigest()


class SemanticEncoderUnavailable(RuntimeError):
    pass


class SemanticEncoder:
    def __init__(self, model_name: str = C.SEM_MODEL, prefix: str = C.SEM_PREFIX, max_len: int = C.SEM_MAX_LEN):
        self.model_name, self.prefix, self.max_len = model_name, prefix, max_len
        self._model = None
        self._lock = threading.Lock()
        self._cache: dict[str, np.ndarray] | None = None
        self._dirty = False
        self.error: str | None = None
        self.load_seconds: float | None = None

    @property
    def ready(self) -> bool:
        return self._model is not None

    def load(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is None:
                t = time.time()
                try:
                    from recsys.encoder import shared_model
                    self._model = shared_model(self.model_name)
                    self.load_seconds = time.time() - t
                    log.info("Đã nạp %s trong %.1fs", self.model_name, self.load_seconds)
                except Exception as e:  # noqa: BLE001
                    self.error = str(e)
                    raise SemanticEncoderUnavailable(str(e)) from e
        return self._model

    # ---------------------------------------------------------------- bộ đệm
    @staticmethod
    def cache_path() -> Path:
        from app.core.config import get_settings
        return get_settings().artifacts_dir / "cache" / "bge_m3_chunks.npz"

    def cache(self) -> dict[str, np.ndarray]:
        if self._cache is None:
            p = self.cache_path()
            self._cache = {}
            if p.exists():
                z = np.load(p)
                self._cache = dict(zip(z["keys"].tolist(), z["vecs"].astype(np.float32)))
        return self._cache

    def save_cache(self) -> None:
        if not self._dirty or self._cache is None:
            return
        p = self.cache_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        keys = list(self._cache)
        tmp = p.with_suffix(".tmp.npz")
        np.savez(tmp, keys=np.array(keys), vecs=np.stack([self._cache[k] for k in keys]).astype(np.float32))
        tmp.replace(p)
        self._dirty = False

    # ---------------------------------------------------------------- mã hóa
    def _raw(self, texts: list[str], batch_size: int) -> np.ndarray:
        from recsys.encoder import ENCODE_LOCK
        m = self.load()
        with ENCODE_LOCK:
            m.max_seq_length = self.max_len
            E = m.encode([self.prefix + t for t in texts], batch_size=batch_size, normalize_embeddings=True,
                         convert_to_numpy=True, show_progress_bar=False)
        return np.asarray(E, np.float32)

    def encode(self, texts: list[str], batch_size: int = 8, use_cache: bool = True) -> np.ndarray:
        has = np.array([bool(t) for t in texts], bool)
        out = np.zeros((len(texts), C.SEM_DIM), np.float32)
        if not has.any():
            return out
        uniq = list(dict.fromkeys(t for t in texts if t))
        cache = self.cache() if use_cache else {}
        todo = [t for t in uniq if sha1(t) not in cache]
        if todo:
            E = self._raw(todo, batch_size)
            if use_cache:
                for t, v in zip(todo, E):
                    cache[sha1(t)] = v
                self._dirty = True
            else:
                cache = {sha1(t): v for t, v in zip(todo, E)}
        for r, t in enumerate(texts):
            if t:
                out[r] = cache[sha1(t)]
        return out


semantic_encoder = SemanticEncoder()
