"""Cấu hình của AI Recommendation Engine.

Mọi giá trị dưới đây được lấy NGUYÊN VĂN từ cấu hình đã được chọn trên tập val trong
`Baseline_Final.ipynb` (ô 2, 5, 6, 7, 8, 12, 15). Không thay đổi các giá trị này nếu không có
thực nghiệm mới hỗ trợ.
"""
from __future__ import annotations

from dataclasses import dataclass, field

SEED = 0

# --- Trọng số lịch sử học (hàm `wmat`, cách 'gan_day_1') ---------------------------------------
# w_j = 0.5 ** (số khóa lùi về trước tính từ khóa gần nhất / HALF_LIFE)
RECENCY_HALF_LIFE = 1.0

# --- BM25 (ô 6): cấu hình được chọn k1=0.9, b=1.0, tách từ 'don_doi', truy vấn 'day_du', gộp 'tong'
BM25_K1 = 0.9
BM25_B = 1.0
BM25_VECTORIZER = dict(stop_words="english", min_df=3, max_df=0.5, ngram_range=(1, 2), max_features=300_000)

# --- BGE (ô 7): BAAI/bge-m3, văn bản 'firstp' (đoạn đầu), tối đa 512 token, gộp 'tong'
EMBED_MODEL = "BAAI/bge-m3"
EMBED_MAX_LEN = 512
EMBED_DIM = 1024

# --- Hồ sơ người học (ô 8): ngành + sở thích + mục tiêu nghề nghiệp, KHÔNG dùng chỉ dẫn truy vấn
PROFILE_FIELDS = (("field_of_study", "Field of study"), ("interests", "Interests"), ("career_goal", "Career goal"))
PROFILE_INSTRUCTION = ""  # notebook: chi_dan=False cho nDCG@10 cao hơn (0.1410 so với 0.0918)
SEARCH_INSTRUCTION = ""   # dùng cùng cách mã hóa truy vấn như hồ sơ để nhất quán với thực nghiệm

# --- NCF / NeuMF (ô 12): cấu hình chọn f=64, wd=0, 24 epoch
NCF_FACTORS = 64
NCF_WEIGHT_DECAY = 0.0
NCF_EPOCHS = 24
NCF_NEG = 4
NCF_LR = 1e-3
NCF_BATCH = 2048

# --- Lai (ô 15): cấu hình 'lai tat ca' được chọn trên val (65.511 tổ hợp), nDCG@10 val 0.641, test 0.6258
COMPONENTS = ("tfidf", "bm25", "sbert", "bge", "ho_so", "ncf", "chuyen", "pho_bien")


@dataclass(frozen=True)
class EnsembleConfig:
    name: str = "lai tat ca"
    weights: dict[str, float] = field(default_factory=lambda: {
        "tfidf": 0.0, "bm25": 0.25, "sbert": 0.0, "bge": 0.25,
        "ho_so": 0.25, "ncf": 1.0, "chuyen": 1.0, "pho_bien": 0.25,
    })
    # Kết quả thực nghiệm đi kèm để hiển thị (đọc từ output notebook, ô 15 và 17)
    val_ndcg10: float = 0.641
    test_ndcg10: float = 0.6258
    test_hr10: float = 0.7804
    test_mrr: float = 0.5837

    @property
    def active(self) -> dict[str, float]:
        return {c: w for c, w in self.weights.items() if w > 0}


ENSEMBLE = EnsembleConfig()

# Tên hiển thị trên giao diện: dùng thuật ngữ chuẩn tiếng Anh (khóa nội bộ giữ nguyên như notebook).
COMPONENT_LABELS = {
    "bm25": "BM25",
    "bge": "BGE",
    "ho_so": "User Profile (BGE)",
    "ncf": "NCF",
    "chuyen": "Markov Order-1",
    "pho_bien": "MostPop",
}
# CF = Collaborative Filtering, CBF = Content-Based Filtering, Baseline = phương pháp đối chứng.
# Chỉ dùng để hiển thị / nhóm màu; không ảnh hưởng cách tính điểm.
COMPONENT_GROUP = {"bm25": "CBF", "bge": "CBF", "ho_so": "CBF", "ncf": "CF", "chuyen": "CF", "pho_bien": "Baseline"}

ARTIFACT_VERSION = "final-v1"
