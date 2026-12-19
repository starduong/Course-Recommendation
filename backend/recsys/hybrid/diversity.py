"""Vector nội dung của khóa (dùng cho câu "Khóa đã học" trong phần giải thích).

Vector nội dung của khóa = trung bình vector BGE-M3 của chunk tên + kỹ năng + mục tiêu học (có mặt), chuẩn hóa L2.
"""
from __future__ import annotations

import numpy as np

DIVERSITY_CHUNKS = ("title", "skills", "learn")


def item_vectors(E: dict[str, np.ndarray], HAS: dict[str, np.ndarray]) -> np.ndarray:
    """Vector nội dung của khóa (câu Khóa đã học): trung bình BGE-M3 của chunk tên + kỹ năng + mục tiêu học (có mặt), L2."""
    acc = np.zeros_like(next(iter(E.values())), dtype=np.float32)
    for k in DIVERSITY_CHUNKS:
        acc += E[k] * HAS[k][:, None]
    n = np.linalg.norm(acc, axis=1, keepdims=True)
    return (acc / np.maximum(n, 1e-9)).astype(np.float32)
