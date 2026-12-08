"""Truy hồi vector bằng pgvector (PostgreSQL).

Mọi vector (khóa học, User Profile) đã chuẩn hóa L2, nên:
    cosine_distance = vector <=> q = 1 − cos(vector, q)   →   similarity = 1 − distance
Tìm kiếm là **chính xác** (exact, quét toàn bộ 4.014 vector, vài ms) – cho kết quả giống hệt tích vô hướng
`E · q`. Không tạo chỉ mục ANN (HNSW/IVFFlat): với vài nghìn dòng quét chính xác vẫn nhanh, còn ANN có thể làm
thay đổi Top-K; khi catalog lên hàng trăm nghìn khóa có thể thêm:
    CREATE INDEX ON course_embeddings USING hnsw (vector vector_cosine_ops);
"""
from __future__ import annotations

from collections.abc import Iterable

import numpy as np
from sqlalchemy import and_, exists, select, true
from sqlalchemy.orm import Session

from app.db import models as M
from recsys import config as RC


def nearest_courses(db: Session, qvec: np.ndarray, k: int, *, only_active: bool = True, level: str | None = None,
                    domain: str | None = None, exclude_course_ids: Iterable[int] = ()) -> list[tuple[M.Course, float]]:
    """Top-k khóa học theo cosine similarity với `qvec` (pgvector `<=>`). Trả về [(Course, similarity)]."""
    q = np.asarray(qvec, dtype=np.float32)
    dist = M.CourseEmbedding.vector.cosine_distance(q)
    stmt = (select(M.Course, (1 - dist).label("sim"))
            .join(M.CourseEmbedding, and_(M.CourseEmbedding.course_id == M.Course.id,
                                          M.CourseEmbedding.model_name == RC.EMBED_MODEL)))
    if only_active:
        stmt = stmt.where(M.Course.is_active == true())
    if level:
        stmt = stmt.where(M.Course.level == level)
    if domain:
        stmt = stmt.where(exists().where(M.CourseCategory.course_id == M.Course.id, M.CourseCategory.name == domain))
    ex = list(exclude_course_ids)
    if ex:
        stmt = stmt.where(M.Course.id.not_in(ex))
    stmt = stmt.order_by(dist, M.Course.vector_index).limit(k)
    return [(c, float(s)) for c, s in db.execute(stmt).all()]


def course_vector(db: Session, course_id: int) -> np.ndarray | None:
    v = db.scalar(select(M.CourseEmbedding.vector).where(M.CourseEmbedding.course_id == course_id,
                                                          M.CourseEmbedding.model_name == RC.EMBED_MODEL))
    return None if v is None else np.asarray(v, dtype=np.float32)


def course_vectors(db: Session, course_ids: Iterable[int] | None = None) -> dict[int, np.ndarray]:
    """{course_id: vector} (chuẩn hóa L2) đọc từ pgvector; None = toàn bộ catalog."""
    stmt = select(M.CourseEmbedding.course_id, M.CourseEmbedding.vector).where(M.CourseEmbedding.model_name == RC.EMBED_MODEL)
    if course_ids is not None:
        stmt = stmt.where(M.CourseEmbedding.course_id.in_(list(course_ids)))
    return {cid: np.asarray(v, dtype=np.float32) for cid, v in db.execute(stmt).all()}


def max_abs_diff_with_artifact(db: Session, E: np.ndarray) -> float:
    """Kiểm tra vector trong pgvector trùng ma trận embedding của artifact (dùng cho engine)."""
    rows = db.execute(select(M.Course.vector_index, M.CourseEmbedding.vector)
                      .join(M.CourseEmbedding, M.CourseEmbedding.course_id == M.Course.id)
                      .where(M.CourseEmbedding.model_name == RC.EMBED_MODEL)).all()
    if len(rows) != E.shape[0]:
        return float("inf")
    return max(float(np.abs(np.asarray(v, np.float32) - E[i]).max()) for i, v in rows)
