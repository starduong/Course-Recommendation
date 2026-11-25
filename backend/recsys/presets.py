"""Các cấu hình lai đã được thực nghiệm trong notebook (ô 15 – bảng LAI, val nDCG@10).

Chỉ giữ các cấu hình dùng những thành phần mà engine phục vụ (bỏ cấu hình cần TF-IDF/SBERT,
vì hai thành phần này có trọng số 0 trong cấu hình cuối). Dùng cho trang Technical Demo để so
sánh / ablation, KHÔNG tự đặt trọng số mới.
"""
from __future__ import annotations

PRESETS: dict[str, dict] = {
    "lai_tat_ca": {"label": "Hybrid – all components (default)", "val_ndcg10": 0.641, "test_ndcg10": 0.6258,
                   "weights": {"bm25": 0.25, "bge": 0.25, "ho_so": 0.25, "ncf": 1.0, "chuyen": 1.0, "pho_bien": 0.25}},
    "lai_cf": {"label": "Hybrid CF (NCF + Markov Order-1)", "val_ndcg10": 0.636,
               "weights": {"ncf": 0.25, "chuyen": 0.25}},
    "bm25_chuyen": {"label": "BM25 + Markov Order-1", "val_ndcg10": 0.639,
                    "weights": {"bm25": 0.25, "chuyen": 1.0}},
    "bm25_ncf": {"label": "BM25 + NCF", "val_ndcg10": 0.577, "weights": {"bm25": 0.25, "ncf": 1.0}},
    "ncf_bge": {"label": "NCF + BGE", "val_ndcg10": 0.567, "weights": {"bge": 0.25, "ncf": 1.0}},
    "ncf_ho_so": {"label": "NCF + User Profile (BGE)", "val_ndcg10": 0.522, "weights": {"ho_so": 0.25, "ncf": 1.0}},
    "bm25_bge": {"label": "BM25 + BGE", "val_ndcg10": 0.507, "weights": {"bm25": 0.5, "bge": 0.25}},
    "bm25_ho_so": {"label": "BM25 + User Profile (BGE)", "val_ndcg10": 0.501, "weights": {"bm25": 1.0, "ho_so": 0.25}},
    "chi_bm25": {"label": "BM25 only", "val_ndcg10": 0.5029, "weights": {"bm25": 1.0}},
    "chi_bge": {"label": "BGE only", "val_ndcg10": 0.4360, "weights": {"bge": 1.0}},
    "chi_ho_so": {"label": "User Profile (BGE) only", "val_ndcg10": 0.1410, "weights": {"ho_so": 1.0}},
    "chi_ncf": {"label": "NCF only", "val_ndcg10": None, "test_ndcg10": 0.5275, "weights": {"ncf": 1.0}},
    "chi_chuyen": {"label": "Markov Order-1 only", "val_ndcg10": None, "test_ndcg10": 0.6225, "weights": {"chuyen": 1.0}},
}
DEFAULT_PRESET = "lai_tat_ca"


# Kết quả trên tập TEST của từng phương pháp riêng lẻ – chép nguyên văn từ output ô 17 của
# Baseline_Final.ipynb (bảng RES, file ket_qua_test.csv). Chỉ dùng để hiển thị bảng benchmark.
# `notebook_name` là tên trong notebook; `name` là tên chuẩn tiếng Anh hiển thị trên giao diện.
BENCHMARK_SOURCE = "Baseline_Final.ipynb – ô 17 (test set, 95% CI cho nDCG@10)"
BENCHMARK: list[dict] = [
    {"name": "Markov Order-1", "group": "CF", "notebook_name": "Chuyen tiep", "component": "chuyen",
     "HR@5": 0.7147, "HR@10": 0.7739, "HR@20": 0.8310, "nDCG@10": 0.6225, "MRR": 0.5814},
    {"name": "NCF", "group": "CF", "notebook_name": "NCF", "component": "ncf",
     "HR@5": 0.6593, "HR@10": 0.7350, "HR@20": 0.8019, "nDCG@10": 0.5275, "MRR": 0.4696},
    {"name": "BM25", "group": "CBF", "notebook_name": "BM25", "component": "bm25",
     "HR@5": 0.6429, "HR@10": 0.7170, "HR@20": 0.7779, "nDCG@10": 0.5001, "MRR": 0.4386},
    {"name": "TF-IDF", "group": "CBF", "notebook_name": "TF-IDF", "component": None,
     "HR@5": 0.6204, "HR@10": 0.7062, "HR@20": 0.7712, "nDCG@10": 0.4942, "MRR": 0.4352},
    {"name": "BGE", "group": "CBF", "notebook_name": "BGE", "component": "bge",
     "HR@5": 0.5695, "HR@10": 0.6776, "HR@20": 0.7594, "nDCG@10": 0.4308, "MRR": 0.3631},
    {"name": "SBERT", "group": "CBF", "notebook_name": "SBERT", "component": None,
     "HR@5": 0.5786, "HR@10": 0.6760, "HR@20": 0.7446, "nDCG@10": 0.4303, "MRR": 0.3619},
    {"name": "MostPop", "group": "Baseline", "notebook_name": "Pho bien", "component": "pho_bien",
     "HR@5": 0.1506, "HR@10": 0.2379, "HR@20": 0.3581, "nDCG@10": 0.1236, "MRR": 0.1105},
    {"name": "User Profile (BGE)", "group": "CBF", "notebook_name": "Ho so", "component": "ho_so",
     "HR@5": 0.1353, "HR@10": 0.2597, "HR@20": 0.4040, "nDCG@10": 0.1219, "MRR": 0.1028},
    {"name": "Random", "group": "Baseline", "notebook_name": "Ngau nhien (ky vong)", "component": None,
     "HR@5": 0.0288, "HR@10": 0.0576, "HR@20": 0.1153, "nDCG@10": 0.0262, "MRR": 0.0331},
]
# Cấu hình lai cuối cùng (cùng bảng) để đối chiếu với các phương pháp riêng lẻ.
BENCHMARK_HYBRID = {"name": "Hybrid – all components", "group": "Hybrid", "notebook_name": "lai tat ca",
                    "HR@5": 0.7190, "HR@10": 0.7804, "HR@20": 0.8369, "nDCG@10": 0.6258, "MRR": 0.5837}
