"""Bộ mã hóa văn bản BGE-M3 – nạp một lần, dùng chung cho mọi request (thread-safe)."""
from __future__ import annotations

import logging
import threading
import time

import numpy as np

from . import config as C

log = logging.getLogger(__name__)

# Một SentenceTransformer cho mỗi tên mô hình trong tiến trình: bge-m3 dùng chung cho taxonomy (512 token)
# và thành phần ngữ nghĩa của lai (recsys/hybrid/encoder.py, 2.048 token) – max_seq_length đặt lại trong khóa ENCODE_LOCK.
_MODELS: dict[str, object] = {}
_MODELS_LOCK = threading.Lock()
ENCODE_LOCK = threading.Lock()


def shared_model(name: str, device: str = "cpu"):
    with _MODELS_LOCK:
        if name not in _MODELS:
            from sentence_transformers import SentenceTransformer
            _MODELS[name] = SentenceTransformer(name, device=device)
        return _MODELS[name]


class EncoderUnavailable(RuntimeError):
    """Mô hình embedding chưa sẵn sàng hoặc không tải được."""


class TextEncoder:
    def __init__(self, model_name: str = C.EMBED_MODEL, max_len: int = C.EMBED_MAX_LEN, device: str = "cpu"):
        self.model_name, self.max_len, self.device = model_name, max_len, device
        self._model = None
        self._lock = threading.Lock()
        self._encode_lock = threading.Lock()
        self.error: str | None = None
        self.load_seconds: float | None = None

    @property
    def ready(self) -> bool:
        return self._model is not None

    def load(self) -> None:
        with self._lock:
            if self._model is not None:
                return
            t0 = time.time()
            try:
                self._model = shared_model(self.model_name, self.device)
                self.error = None
                self.load_seconds = time.time() - t0
                log.info("Đã nạp %s trong %.1fs", self.model_name, self.load_seconds)
            except Exception as e:  # noqa: BLE001 - báo lỗi rõ ràng cho health check
                self.error = f"{type(e).__name__}: {e}"
                log.exception("Không nạp được mô hình %s", self.model_name)
                raise EncoderUnavailable(self.error) from e

    def encode(self, texts: list[str], batch_size: int = 32, prefix: str = "") -> np.ndarray:
        if self._model is None:
            self.load()
        with ENCODE_LOCK:  # SentenceTransformer trên CPU không nên chạy song song nhiều luồng
            self._model.max_seq_length = self.max_len
            E = self._model.encode([prefix + t for t in texts], batch_size=batch_size, normalize_embeddings=True,
                                   convert_to_numpy=True, show_progress_bar=False)
        E = E.astype(np.float32)
        E /= np.linalg.norm(E, axis=1, keepdims=True).clip(1e-9)
        return E

    def encode_one(self, text: str, prefix: str = "") -> np.ndarray:
        return self.encode([text], batch_size=1, prefix=prefix)[0]
