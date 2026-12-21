"""Cấu hình bộ mã hóa bge-m3 dùng cho gợi ý ngành / nghề (taxonomy). Mục "Similar courses" đã gỡ 17/12/2026.

Gợi ý khóa học nay do mô hình lai trong `recsys/hybrid/` đảm nhiệm (docs/HYBRID_RECOMMENDER.md). Đường gợi ý cũ của
Baseline_Final.ipynb (ensemble 'lai tat ca' có Markov, NCF…) đã gỡ ngày 07/12/2026 – mã lưu trong
backend/backups/removed_markov_legacy_*.zip. Chức năng Semantic Search (BM25 toàn văn + bge-m3) cũng đã gỡ
(backups/removed_semantic_search_*.zip).
"""
from __future__ import annotations

# --- Embedding khóa học: BAAI/bge-m3, văn bản `van_ban`, tối đa 512 token, chuẩn hóa L2
EMBED_MODEL = "BAAI/bge-m3"
EMBED_MAX_LEN = 512
EMBED_DIM = 1024

# --- Câu tóm tắt hồ sơ (hiển thị)
PROFILE_FIELDS = (("field_of_study", "Field of study"), ("interests", "Interests"), ("career_goal", "Career goal"))

ARTIFACT_VERSION = "emb-v3"
