"""Bộ mã hóa ngữ nghĩa của lai: intfloat/e5-base-v2 (768 chiều), tiền tố 'query: ' cho mọi văn bản như notebook."""
from __future__ import annotations

import logging
import threading
import time

import numpy as np

from . import config as C

log = logging.getLogger(__name__)


class SemanticEncoderUnavailable(RuntimeError):
    pass


class SemanticEncoder:
    def __init__(self, model_name: str = C.SEM_MODEL, prefix: str = C.SEM_PREFIX, max_len: int = C.SEM_MAX_LEN):
        self.model_name, self.prefix, self.max_len = model_name, prefix, max_len
        self._model = None
        self._lock = threading.Lock()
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
                    from sentence_transformers import SentenceTransformer
                    m = SentenceTransformer(self.model_name, device="cpu")
                    m.max_seq_length = self.max_len
                    self._model = m
                    self.load_seconds = time.time() - t
                    log.info("Đã nạp %s trong %.1fs", self.model_name, self.load_seconds)
                except Exception as e:  # noqa: BLE001
                    self.error = str(e)
                    raise SemanticEncoderUnavailable(str(e)) from e
        return self._model

    def encode(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        """Văn bản rỗng → vector 0 (như notebook: E * has)."""
        has = np.array([bool(t) for t in texts])
        out = np.zeros((len(texts), C.SEM_DIM), np.float32)
        if has.any():
            uniq = list(dict.fromkeys(t for t in texts if t))
            E = self.load().encode([self.prefix + t for t in uniq], batch_size=batch_size, normalize_embeddings=True,
                                   convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
            pos = {t: k for k, t in enumerate(uniq)}
            for r, t in enumerate(texts):
                if t:
                    out[r] = E[pos[t]]
        return out


semantic_encoder = SemanticEncoder()
