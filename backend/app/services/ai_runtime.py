"""Bộ mã hóa bge-m3 và artifact embedding khóa học (một thể hiện trong tiến trình).

Còn dùng cho:
- gợi ý gần nghĩa khi chọn ngành ISCED / nghề O*NET (taxonomy_service – mã hóa chữ người học gõ);
- kiểm tra vector khóa học trong pgvector (course_embeddings, mục "Similar courses") khớp artifact (trang Admin).
Chức năng Semantic Search (trang /search, BM25 toàn văn) đã gỡ ngày 07/12/2026. Gợi ý khóa học: hybrid_service.py.
"""
from __future__ import annotations

import logging
import os
import threading
import time

from app.core.config import get_settings
from app.core.errors import ServiceUnavailable
from recsys import artifacts as A
from recsys.encoder import EncoderUnavailable, TextEncoder

log = logging.getLogger(__name__)


class AIRuntime:
    def __init__(self) -> None:
        s = get_settings()
        if s.hf_offline:
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        self.encoder = TextEncoder()
        self._art: A.Artifacts | None = None
        self._lock = threading.Lock()
        self.artifacts_error: str | None = None
        self.loaded_at: float | None = None

    # ------------------------------------------------------------------ artifact embedding khóa học
    def artifacts(self) -> A.Artifacts:
        if self._art is not None:
            return self._art
        with self._lock:
            if self._art is None:
                try:
                    self._art = A.load(get_settings().artifacts_dir)
                    self.artifacts_error, self.loaded_at = None, time.time()
                except A.ArtifactError as e:
                    self.artifacts_error = str(e)
                    log.error("Không nạp được artifact embedding: %s", e)
                    raise ServiceUnavailable(f"Artifact embedding chưa sẵn sàng: {e}", "artifacts_unavailable") from e
        return self._art

    def reload(self) -> None:
        with self._lock:
            self._art = None
        self.artifacts()

    # ------------------------------------------------------------------ encoder
    def encode(self, texts: list[str]):
        try:
            return self.encoder.encode(texts)
        except EncoderUnavailable as e:
            raise ServiceUnavailable(f"Mô hình embedding {self.encoder.model_name} không tải được: {e}",
                                     "model_unavailable") from e

    def preload(self) -> None:
        try:
            self.encoder.load()
        except EncoderUnavailable:
            pass  # lỗi đã được ghi log; health check sẽ báo


runtime = AIRuntime()
