"""Bộ mã hóa bge-m3 dùng cho tra cứu danh mục (một thể hiện trong tiến trình).

Ô chọn ngành CIP 2020 / nghề O*NET không còn gợi ý gần nghĩa (26/12/2026: chỉ khớp tất định + khớp chữ, taxonomy_service);
bộ này còn dùng cho scripts/migrate_taxonomy.py và health check. Mô hình SentenceTransformer dùng chung (recsys/encoder).
Gợi ý khóa học dùng bộ mã hóa riêng của mô hình lai (recsys/hybrid/encoder.py, hybrid_service.py).
Đã gỡ: Semantic Search (07/12/2026); artifact embedding toàn văn của khóa + bảng course_embeddings ("Similar courses",
giao diện không hiển thị) – 17/12/2026, scripts/migrate_db_optimize.py.
"""
from __future__ import annotations

import logging
import os

from app.core.config import get_settings
from app.core.errors import ServiceUnavailable
from recsys.encoder import EncoderUnavailable, TextEncoder

log = logging.getLogger(__name__)


class AIRuntime:
    def __init__(self) -> None:
        if get_settings().hf_offline:
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        self.encoder = TextEncoder()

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
