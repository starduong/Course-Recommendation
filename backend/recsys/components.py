"""Các thành phần tính điểm, chuyển từ `Baseline_Final.ipynb` và giữ nguyên công thức.

Tất cả các hàm làm việc theo lô (ma trận người × khóa) để vừa phục vụ API (1 người),
vừa phục vụ script kiểm chứng tái lập số liệu của notebook (hàng nghìn người).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import scipy.sparse as sp
from sklearn.feature_extraction.text import CountVectorizer

from . import config as C


# ---------------------------------------------------------------- trọng số lịch sử (wmat)
def recency_weights(n: int, half_life: float = C.RECENCY_HALF_LIFE) -> np.ndarray:
    """Trọng số 'gan_day_h' cho n khóa đã sắp theo (ngày, courseId) tăng dần.

    notebook: w = 0.5 ** (groupby('u').cumcount(ascending=False) / h) → khóa gần nhất có w = 1.
    """
    back = np.arange(n - 1, -1, -1, dtype=float)
    return 0.5 ** (back / float(half_life))


def history_matrix(hist: pd.DataFrame, n_users: int, n_items: int) -> np.ndarray:
    """Ma trận trọng số người × khóa từ bảng lịch sử có cột u, i, ngay, courseId (như `wmat`)."""
    h = hist.sort_values(["u", "ngay", "courseId"])
    w = 0.5 ** (h.groupby("u").cumcount(ascending=False).values / C.RECENCY_HALF_LIFE)
    M = np.zeros((n_users, n_items), np.float32)
    M[h.u.values, h.i.values] = w
    return M


# ---------------------------------------------------------------- BM25 (ô 6)
def _idf(Cnt: sp.csr_matrix) -> np.ndarray:
    df = np.bincount(Cnt.indices, minlength=Cnt.shape[1]).astype(np.float32)
    return np.log1p((Cnt.shape[0] - df + 0.5) / (df + 0.5))


def bm25_course_matrix(texts: list[str], k1: float = C.BM25_K1, b: float = C.BM25_B) -> np.ndarray:
    """G[a, b] = điểm BM25 của khóa b khi truy vấn là tập từ của khóa a (truy vấn 'day_du')."""
    Cnt = CountVectorizer(dtype=np.float32, **C.BM25_VECTORIZER).fit_transform(texts).tocsr()
    dl = np.asarray(Cnt.sum(1)).ravel()
    norm_ = k1 * (1 - b + b * dl / dl.mean())
    D = Cnt.copy()
    rows_ = np.repeat(np.arange(Cnt.shape[0]), np.diff(Cnt.indptr))
    D.data = (_idf(Cnt)[D.indices] * Cnt.data * (k1 + 1) / (Cnt.data + norm_[rows_])).astype(np.float32)
    Q = Cnt.copy()
    Q.data[:] = 1
    return (Q @ D.T).toarray().astype(np.float32)


# ---------------------------------------------------------------- chuyển tiếp & phổ biến (ô 11)
def transition_and_popularity(all_hist: pd.DataFrame, n_items: int) -> tuple[np.ndarray, np.ndarray]:
    """P[a, b] = xác suất học b ngay sau a; pop = log(1 + số lượt học).

    Notebook tính lại theo từng quý để đánh giá sạch theo thời gian; ở production dùng toàn bộ
    dữ liệu đã quan sát (cùng công thức, chỉ khác mốc cắt).
    """
    a = all_hist.sort_values(["u", "ngay", "courseId"]).reset_index(drop=True)
    nx = a.groupby("u").i.shift(-1)
    m = nx.notna()
    M = np.zeros((n_items, n_items), np.float32)
    np.add.at(M, (a.i[m].values, nx[m].astype(int).values), 1)
    P = M / M.sum(1, keepdims=True).clip(1)
    pop = np.log1p(np.bincount(a.i.values, minlength=n_items)).astype(np.float32)
    return P.astype(np.float32), pop


# ---------------------------------------------------------------- hồ sơ người học (ô 8)
def profile_text(field_of_study: str | None, interests: str | None, career_goal: str | None) -> str:
    """'Field of study: X. Interests: Y. Career goal: Z.' – bỏ trường rỗng (như HS_TEXT)."""
    vals = {"field_of_study": field_of_study, "interests": interests, "career_goal": career_goal}
    return " ".join(f"{lab}: {vals[c]}." for c, lab in C.PROFILE_FIELDS
                    if isinstance(vals[c], str) and vals[c].strip())


# ---------------------------------------------------------------- chuẩn hóa z và lai (ô 15)
def zscore(x: np.ndarray, seen: np.ndarray) -> np.ndarray:
    """Chuẩn hóa z theo từng người chỉ trên các khóa chưa học; khóa đã học = -1e4 (như `zmat`)."""
    x = np.array(x, dtype=np.float32, copy=True)
    x[seen] = np.nan
    with np.errstate(invalid="ignore", divide="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            mu = np.nanmean(x, 1, keepdims=True)
            sd = np.sqrt(np.nanmean((x - mu) ** 2, 1, keepdims=True)).clip(1e-6)
            z = np.nan_to_num((x - mu) / sd, nan=0.0, posinf=0.0, neginf=0.0)
    z[seen] = -1e4
    return z.astype(np.float32)


def ensemble(raw: dict[str, np.ndarray], seen: np.ndarray, weights: dict[str, float]):
    """Tổng có trọng số của các điểm đã chuẩn hóa z. Trả về (điểm lai, {thành phần: z})."""
    Z = {c: zscore(raw[c], seen) for c, w in weights.items() if w > 0}
    S = sum(weights[c] * Z[c] for c in Z)
    return S.astype(np.float32), Z


# ---------------------------------------------------------------- đánh giá (ô 3)
def ranks(S: np.ndarray, seen: np.ndarray, target: np.ndarray) -> np.ndarray:
    """Hạng của khóa đáp án; bỏ khóa đã học; điểm bằng nhau tính hạng giữa."""
    S = np.array(S, dtype=np.float32, copy=True)
    S[seen] = -np.inf
    ts = S[np.arange(len(S)), target][:, None]
    return (S > ts).sum(1) + ((S == ts).sum(1) - 1) / 2 + 1


def metrics(r: np.ndarray, ks=(5, 10, 20)) -> dict[str, float]:
    m = {}
    for K in ks:
        h = r <= K
        m[f"HR@{K}"] = float(h.mean())
        m[f"nDCG@{K}"] = float(np.where(h, 1 / np.log2(r + 1), 0).mean())
    m["MRR"] = float((1 / r).mean())
    return m
