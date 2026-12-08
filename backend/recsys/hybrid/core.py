"""Hàm lõi của phương pháp lai – chép công thức từ DaiDien_MoHinh.ipynb (ô 3, ô 4), bản numpy (CPU).

- Chunk: mỗi key của khóa học / hồ sơ là một văn bản riêng, chỉ giữ giá trị.
- BM25 chunk × chunk: G[a,b] = nhị phân(C_a) · BM25(C_b)ᵀ – truy vấn là tập từ của chunk a, tài liệu là chunk b.
- Dense chunk × chunk: G[a,b] = E_a · E_bᵀ (cosine, vector đã chuẩn hóa L2).
- `fill`: ô thiếu (khóa không có chunk) nhận trung bình các ô có giá trị → cặp không bị phạt vì thiếu dữ liệu.
- Gộp lịch sử: 'tong' = Σ_j w_j·G[j] hoặc 'max' = max_j w_j·G[j]; w_j = 0,5^k (k = số khóa học sau khóa j).
- `zt`: chuẩn hóa z theo từng người trên khóa CHƯA học, kẹp [-10, 10], khóa đã học = -10.
- Hồi quy logistic ghép 36 ô + ô hồ sơ: điểm = Σ_p coef_p · z_p, rồi chuẩn hóa z lại.
- CombSUM: cộng điểm z của các thành phần, trọng số bằng nhau (Fox & Shaw 1994).
"""
from __future__ import annotations

import warnings

import numpy as np
import scipy.sparse as sp

from . import config as C


# ---------------------------------------------------------------- chunk
def _ok(v) -> bool:
    return isinstance(v, str) and v.strip() != ""


def _lst(v: str) -> str:
    return ", ".join(x.strip() for x in v.split(";") if x.strip()) if v else ""


def course_chunks(title, skills, learn, prereq, description, syllabus) -> dict[str, str]:
    """6 chunk của một khóa (CH trong notebook): rỗng nếu thiếu."""
    raw = {"title": title, "skills": skills, "learn": learn, "prereq": prereq, "description": description,
           "syllabus": syllabus}
    out = {}
    for k in C.COURSE_KEYS:
        v = str(raw[k]).strip() if _ok(raw[k]) else ""
        out[k] = _lst(v) if k in C.LIST_CHUNKS else v
    return out


def profile_chunks(field: str | None, interests: str | None, career_description: str | None,
                   career_name: str | None) -> dict[str, str]:
    """3 chunk hồ sơ (PCH) – dùng chung cho huấn luyện (build_hybrid) và phục vụ (hybrid_service):
    - field: tên ngành đã gắn mã ISCED (tài khoản dataset giữ chữ gốc);
    - career: MÔ TẢ NGHỀ O*NET của mã nghề đã chọn; chỉ khi không có mô tả (chỉ chọn nhóm SOC major) mới dùng tên;
    - interests: giữ dạng 'a; b' như notebook.
    Giá trị không thuộc danh mục (chưa có mã) phải được loại TRƯỚC khi gọi (truyền None)."""
    career = career_description if _ok(career_description) else career_name
    raw = {"field": field, "career": career, "interests": interests}
    return {k: (str(raw[k]).strip() if _ok(raw[k]) else "") for k in C.PROFILE_KEYS}


# ---------------------------------------------------------------- BM25
def idf_(Cm: sp.csr_matrix) -> np.ndarray:
    n = max(int((np.diff(Cm.indptr) > 0).sum()), 1)
    df = np.bincount(Cm.indices, minlength=Cm.shape[1]).astype(np.float32)
    return np.log1p((n - df + 0.5) / (df + 0.5))


def bm25_D(Cm: sp.csr_matrix, k1: float, b: float) -> sp.csr_matrix:
    dl = np.asarray(Cm.sum(1)).ravel()
    avg = dl[dl > 0].mean() if (dl > 0).any() else 1.0
    nrm = k1 * (1 - b + b * dl / avg)
    D = Cm.copy().astype(np.float32)
    rows = np.repeat(np.arange(Cm.shape[0]), np.diff(Cm.indptr))
    D.data = (idf_(Cm)[Cm.indices] * Cm.data * (k1 + 1) / (Cm.data + nrm[rows])).astype(np.float32)
    return D.tocsr()


def binq(Cm: sp.csr_matrix) -> sp.csr_matrix:
    Q = Cm.copy().astype(np.float32)
    Q.data[:] = 1
    return Q.tocsr()


def dense(A) -> np.ndarray:
    return A.toarray().astype(np.float32) if sp.issparse(A) else np.asarray(A, np.float32)


def fill(G: np.ndarray, ha: np.ndarray, hb: np.ndarray) -> np.ndarray:
    m = ha[:, None] & hb[None, :]
    G = np.array(G, dtype=np.float32, copy=True)
    if m.any() and (~m).any():
        G[~m] = G[m].mean()
    return G


def fill_rows(S: np.ndarray, has_q: np.ndarray, hb: np.ndarray, value: float) -> np.ndarray:
    """fill cho ô hồ sơ ở lúc phục vụ: ô thiếu nhận giá trị trung bình đã lưu lúc huấn luyện."""
    m = has_q[:, None] & hb[None, :]
    S = np.array(S, dtype=np.float32, copy=True)
    if (~m).any():
        S[~m] = value
    return S


# ---------------------------------------------------------------- gộp lịch sử, chuẩn hóa z
def agg(G: np.ndarray, Wd: np.ndarray, gop: str) -> np.ndarray:
    if gop == "tong":
        return (Wd @ G).astype(np.float32)
    S = np.full((Wd.shape[0], G.shape[1]), -np.inf, np.float32)   # G có thể chỉ gồm các hàng của khóa đã học
    for j in np.where((Wd > 0).any(0))[0]:
        m = Wd[:, j] > 0
        S[m] = np.maximum(S[m], Wd[m, j, None] * G[j][None])
    return S


def zt(S: np.ndarray, seen: np.ndarray) -> np.ndarray:
    x = np.array(S, dtype=np.float32, copy=True)
    x[seen] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        with np.errstate(invalid="ignore", divide="ignore", over="ignore"):
            mu = np.nanmean(x, 1, keepdims=True)
            sd = np.sqrt(np.nanmean((x - mu) ** 2, 1, keepdims=True))
            sd = np.where(np.isnan(sd), np.nan, np.maximum(sd, 1e-6))
            z = np.nan_to_num((x - mu) / sd, nan=0.0, posinf=0.0, neginf=0.0)
    z = np.clip(z, -C.Z_CLIP, C.Z_CLIP).astype(np.float32)
    z[seen] = -C.Z_CLIP
    return z


def combsum(Zs: list[np.ndarray]) -> np.ndarray:
    return np.sum([z.astype(np.float32) for z in Zs], axis=0)


def recency_weights(n: int) -> np.ndarray:
    """0,5^k cho n khóa đã sắp theo thời gian tăng dần (khóa gần nhất = 1)."""
    return 0.5 ** np.arange(n - 1, -1, -1, dtype=np.float64)


# ---------------------------------------------------------------- đo
def rank_of(S: np.ndarray, seen: np.ndarray, target: np.ndarray) -> np.ndarray:
    x = np.array(S, dtype=np.float32, copy=True)
    x[seen] = -1e9
    ts = x[np.arange(len(x)), target][:, None]
    return ((x > ts).sum(1) + ((x == ts).sum(1) - 1) / 2 + 1).astype(np.float64)


def nd(r: np.ndarray) -> np.ndarray:
    return np.where(r <= 10, 1 / np.log2(r + 1), 0.0)


def metrics(r: np.ndarray) -> dict[str, float]:
    return {"nDCG@10": float(nd(r).mean()), "HR@10": float((r <= 10).mean()), "MRR": float((1 / r).mean()),
            "HR@5": float((r <= 5).mean())}


def bootstrap_ci(x: np.ndarray, n: int = 1000, seed: int = C.SEED) -> tuple[float, float]:
    g = np.random.default_rng(seed)
    b = [x[g.integers(0, len(x), len(x))].mean() for _ in range(n)]
    return float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))
