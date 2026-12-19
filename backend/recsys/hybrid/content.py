"""Mô-đun nội dung (bước 7 của BaoCao54_Final_can_bang.ipynb): XGBoost LambdaMART ghép 54 ô.

54 ô = 36 ô lịch sử (6 chunk khóa đã học × 6 chunk khóa ứng viên) + 18 ô hồ sơ (3 chunk hồ sơ × 6 chunk khóa); mỗi ô
là điểm z theo từng người (zt). Cùng một quy trình cho BM25 (từ vựng) và BGE-M3 (ngữ nghĩa), mỗi họ một mô hình.

Tham số (ô 2 notebook): objective rank:ndcg, ndcg@10, eta 0,05, max_depth 6, subsample 0,8, colsample 0,8, min_child_weight 1,
lambdarank_pair_method topk, 10 cặp / mẫu, tree_method hist; tối đa 1.000 vòng, dừng sớm 50 vòng; học trên 80% người
val (nhóm = một người, mọi khóa chưa học, nhãn = khóa đáp án), 20% còn lại để dừng sớm.
Điểm của họ = đầu ra của mô hình → ztk (z không kẹp) trước khi vào công thức λ.
Giải thích: đóng góp từng ô cho một khóa = giá trị SHAP của cây (pred_contribs, Lundberg & Lee 2017) – cộng lại đúng
bằng điểm mô hình.
"""
from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

XGB_PARAMS = dict(objective="rank:ndcg", eval_metric="ndcg@10", eta=0.05, max_depth=6, subsample=0.8, colsample_bytree=0.8,
                  min_child_weight=1, lambdarank_pair_method="topk", lambdarank_num_pair_per_sample=10, tree_method="hist",
                  device="cpu", seed=0)
XGB_ROUNDS, XGB_STOP, XGB_ES_SHARE = 1000, 50, 0.2


def train(Zv: np.ndarray, unseen: np.ndarray, target: np.ndarray, seed: int = 0, log=None):
    """Zv: người × khóa × ô (z của ô, người val), unseen: người × khóa, target: khóa đáp án của từng người.
    → (booster, best_iteration). Đúng hàm xgb_ghep của notebook."""
    import xgboost as xgb
    nu, ni, F = Zv.shape
    lab = np.zeros((nu, ni), np.float32)
    lab[np.arange(nu), target] = 1
    hh = np.random.default_rng(seed).random(nu) < 1 - XGB_ES_SHARE

    def dm(sel):
        m = unseen[sel]
        d_ = xgb.DMatrix(Zv[sel][m].astype(np.float32), label=lab[sel][m])
        d_.set_group(m.sum(1))
        return d_

    bst = xgb.train(XGB_PARAMS, dm(hh), XGB_ROUNDS, evals=[(dm(~hh), "es")], early_stopping_rounds=XGB_STOP,
                    verbose_eval=100 if log else False)
    return bst, int(bst.best_iteration)


class ContentModel:
    """Mô hình XGBoost đã học của một họ (lexical / semantic) – dự đoán + SHAP lúc phục vụ."""

    def __init__(self, path: Path | str, best_iteration: int, n_features: int):
        import xgboost as xgb
        self.bst = xgb.Booster()
        self.bst.load_model(str(path))
        self.bst.set_param({"nthread": 1})          # mỗi request một luồng; nhiều request chạy song song
        self.best_iteration = int(best_iteration)
        self.n_features = int(n_features)
        self._lock = threading.Lock()

    def _dm(self, X: np.ndarray):
        import xgboost as xgb
        return xgb.DMatrix(np.asarray(X, np.float32).reshape(-1, self.n_features))

    def predict(self, X: np.ndarray) -> np.ndarray:
        """X: khóa × ô → điểm của từng khóa."""
        with self._lock:
            return self.bst.predict(self._dm(X), iteration_range=(0, self.best_iteration + 1)).astype(np.float32)

    def contributions(self, X: np.ndarray) -> np.ndarray:
        """X: k × ô → k × (ô + 1) giá trị SHAP (cột cuối = hằng số gốc)."""
        with self._lock:
            return self.bst.predict(self._dm(X), pred_contribs=True,
                                    iteration_range=(0, self.best_iteration + 1)).astype(np.float32)

    def importance(self) -> dict[str, float]:
        """Tổng gain theo ô (f0, f1, …) – lưu trong cấu hình mô hình (độ quan trọng của 54 ô)."""
        return self.bst.get_score(importance_type="total_gain")
