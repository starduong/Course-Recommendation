"""Tiện ích văn bản dùng chung."""
from __future__ import annotations

from . import config as C


def profile_text(field_of_study: str | None, interests: str | None, career_goal: str | None) -> str:
    """Câu tóm tắt hồ sơ để hiển thị: 'Field of study: X. Interests: Y. Career goal: Z.' – bỏ trường rỗng."""
    vals = {"field_of_study": field_of_study, "interests": interests, "career_goal": career_goal}
    return " ".join(f"{lab}: {vals[c]}." for c, lab in C.PROFILE_FIELDS
                    if isinstance(vals[c], str) and vals[c].strip())
