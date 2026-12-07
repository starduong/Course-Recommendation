"""Artifact embedding bge-m3 (mục "Similar courses") và tiện ích dùng chung.

Mô hình gợi ý lai: tests/test_hybrid.py. Đã gỡ: đường gợi ý Baseline (Markov, NCF, ensemble) và Semantic Search.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from recsys import artifacts as A
from recsys import config as C
from recsys.components import profile_text
from recsys.text import split_list

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"
needs_art = pytest.mark.skipif(not (ART / "manifest.json").exists(), reason="chưa build artifacts")


def test_split_list_and_profile_text():
    assert split_list(" a; b ;;c ") == ["a", "b", "c"] and split_list(None) == []
    assert profile_text("CS", None, "Data Scientists") == "Field of study: CS. Career goal: Data Scientists."
    assert profile_text(None, "  ", None) == ""


def test_removed_modules_are_gone():
    for mod in ("recsys.presets", "recsys.ncf", "recsys.engine", "app.services.search_service"):
        assert importlib.util.find_spec(mod) is None, mod
    assert not hasattr(C, "ENSEMBLE") and not hasattr(C, "BM25_VECTORIZER")
    assert set(A.FILES) == {"course_ids", "emb", "manifest"}


@needs_art
def test_artifact_integrity_and_no_legacy_files():
    art = A.load(ART)
    assert np.allclose(np.linalg.norm(art.E, axis=1), 1, atol=1e-3)
    mf = json.loads((ART / "manifest.json").read_text(encoding="utf-8"))
    assert set(mf["sha256"]) == {"course_ids", "emb"} and "bm25" not in mf
    assert not any((ART / f).exists() for f in ("transition.npy", "ncf_neumf.pt", "popularity.npy", "G_bm25.npy"))


@needs_art
def test_artifact_tamper_detected(tmp_path):
    for f in (x for x in ART.iterdir() if x.is_file()):
        (tmp_path / f.name).write_bytes(f.read_bytes())
    E = np.load(tmp_path / A.FILES["emb"])
    E[0, 0] += 1e-3
    np.save(tmp_path / A.FILES["emb"], E)
    with pytest.raises(A.ArtifactError):
        A.load(tmp_path)


def test_normalize_skill_handles_empty_and_html():
    from app.services.profile_service import normalize_skill
    assert normalize_skill(None) is None and normalize_skill("   ") is None and normalize_skill(" ; ") is None
    assert normalize_skill("  Data&nbsp;Analysis  ") == "Data Analysis"  # &nbsp; -> khoảng trắng thường
    assert normalize_skill("R &amp; Python.") == "R & Python"
    assert normalize_skill("Machine   Learning") == "Machine Learning"
