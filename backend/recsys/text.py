"""Tiện ích văn bản dùng chung."""
from __future__ import annotations


def split_list(s: str | None) -> list[str]:
    """'a; b ;; c' → ['a', 'b', 'c'] (các trường danh sách của dữ liệu khóa học / hồ sơ)."""
    if not s or not isinstance(s, str):
        return []
    return [x.strip() for x in s.split(";") if x.strip()]
