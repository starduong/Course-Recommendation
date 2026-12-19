"""Tiện ích dùng chung (tách danh sách, câu tóm tắt hồ sơ, chuẩn hóa kỹ năng).

Mô hình gợi ý lai: tests/test_hybrid.py. Đã gỡ: đường gợi ý Baseline (Markov, NCF, ensemble), Semantic Search và artifact
embedding toàn văn của khóa (course_embeddings, 17/12/2026).
"""
from __future__ import annotations

import importlib.util

from recsys import config as C
from recsys.components import profile_text
from recsys.text import split_list

def test_split_list_and_profile_text():
    assert split_list(" a; b ;;c ") == ["a", "b", "c"] and split_list(None) == []
    assert profile_text("CS", None, "Data Scientists") == "Field of study: CS. Career goal: Data Scientists."
    assert profile_text(None, "  ", None) == ""


def test_removed_modules_are_gone():
    for mod in ("recsys.presets", "recsys.ncf", "recsys.engine", "app.services.search_service", "recsys.artifacts",
                "app.db.vector_store", "scripts.build_artifacts"):
        assert importlib.util.find_spec(mod) is None, mod
    assert not hasattr(C, "ENSEMBLE") and not hasattr(C, "BM25_VECTORIZER")


def test_normalize_skill_handles_empty_and_html():
    from app.services.profile_service import normalize_skill
    assert normalize_skill(None) is None and normalize_skill("   ") is None and normalize_skill(" ; ") is None
    assert normalize_skill("  Data&nbsp;Analysis  ") == "Data Analysis"  # &nbsp; -> khoảng trắng thường
    assert normalize_skill("R &amp; Python.") == "R & Python"
    assert normalize_skill("Machine   Learning") == "Machine Learning"
