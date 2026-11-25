"""Giữ một thể hiện duy nhất của Engine + Encoder trong tiến trình (không nạp lại ở mỗi request)."""
from __future__ import annotations

import logging
import os
import threading
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ServiceUnavailable
from app.db import models as M
from recsys import artifacts as A
from recsys.encoder import EncoderUnavailable, TextEncoder
from recsys.engine import CourseMeta, RecommenderEngine, split_list

log = logging.getLogger(__name__)


class AIRuntime:
    def __init__(self) -> None:
        s = get_settings()
        if s.hf_offline:
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        self.encoder = TextEncoder()
        self._engine: RecommenderEngine | None = None
        self._lock = threading.Lock()
        self.engine_error: str | None = None
        self.loaded_at: float | None = None

    # ------------------------------------------------------------------ engine
    def build_engine(self, db: Session) -> RecommenderEngine:
        s = get_settings()
        art = A.load(s.artifacts_dir)
        rows = db.execute(select(M.Course)).scalars().all()
        if not rows:
            raise A.ArtifactError("Chưa có khóa học trong database. Hãy chạy scripts/import_data.py")
        catalog = [CourseMeta(idx=c.vector_index, course_id=c.course_key, title=c.title, text=c.embedding_text or "",
                              skills=split_list(c.skills_text), required=split_list(c.required_skills_text),
                              domains=split_list(c.domain), subdomains=split_list(c.subdomain), series=c.series,
                              series_order=c.series_order, prereq_source=c.prerequisite_source, level=c.level,
                              learners=c.learners_in_data) for c in rows]
        return RecommenderEngine(art, catalog)

    def engine(self, db: Session) -> RecommenderEngine:
        if self._engine is not None:
            return self._engine
        with self._lock:
            if self._engine is None:
                try:
                    self._engine = self.build_engine(db)
                    self.engine_error, self.loaded_at = None, time.time()
                except (A.ArtifactError, ValueError) as e:
                    self.engine_error = str(e)
                    log.error("Không khởi tạo được engine: %s", e)
                    raise ServiceUnavailable(f"Recommendation engine chưa sẵn sàng: {e}", "engine_unavailable") from e
        return self._engine

    def reload(self, db: Session) -> None:
        with self._lock:
            self._engine = None
        self.engine(db)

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
