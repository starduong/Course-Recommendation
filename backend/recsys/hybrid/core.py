"""Hàm lõi của phương pháp lai – chép công thức từ BaoCao54_Final_can_bang.ipynb (ô 3–7, 21, 25), bản numpy (CPU).

- Chunk: mỗi trường của khóa học / hồ sơ là một văn bản riêng, chỉ giữ giá trị (ô 4: CH, HO_SO; danh sách 'a; b' → 'a, b').
- BM25 chunk × chunk: G[a,b] = nhị phân(C_a) · BM25(C_b)ᵀ – truy vấn là tập từ của chunk a, tài liệu là chunk b (ô 6).
- Dense chunk × chunk: G[a,b] = E_a · E_bᵀ (cosine, vector BGE-M3 đã chuẩn hóa L2) (ô 7).
- `fill`: ô lịch sử thiếu (khóa không có chunk) nhận trung bình các ô có giá trị.
- `trung_tinh`: ô hồ sơ – khóa thiếu chunk nhận điểm trung bình của CHÍNH người đó trên các khóa có chunk.
- Gộp lịch sử: 'tong' = Σ_j w_j·G[j] hoặc 'max' = max_j w_j·G[j]; w_j = 0,5^k (k = số khóa học sau khóa j).
- `zt`: chuẩn hóa z theo từng người trên khóa CHƯA học, kẹp [-10, 10], khóa đã học = -10 (ô 5) – đặc trưng của 54 ô.
- `ztk`: chuẩn hóa z KHÔNG kẹp (ô 5) – điểm Markov dồn vào vài khóa, kẹp ở 10 làm mất thứ tự; dùng cho điểm cuối của
  từng thành phần trước khi trộn bằng công thức λ.
- Công thức λ (ô 25, mục 3b): điểm = λ_u·Markov + (1 − λ_u)·[β·ngữ nghĩa + (1 − β)·BM25], λ_u = n_u / (n_u + μ),
  n_u = Σ_j w_j · (số lượt chuyển đi từ khóa j).
"""
from __future__ import annotations

import warnings

import numpy as np
import scipy.sparse as sp

from . import config as C


# ---------------------------------------------------------------- chunk
def _ok(v) -> bool:
    return isinstance(v, str) and v.strip() != ""


def lst(v: str) -> str:
    return ", ".join(x.strip() for x in v.split(";") if x.strip()) if v else ""


def course_chunks(title, skills, learn, prereq, description, syllabus) -> dict[str, str]:
    """6 chunk của một khóa (CH trong notebook): rỗng nếu thiếu."""
    raw = {"title": title, "skills": skills, "learn": learn, "prereq": prereq, "description": description,
           "syllabus": syllabus}
    out = {}
    for k in C.COURSE_KEYS:
        v = str(raw[k]).strip() if _ok(raw[k]) else ""
        out[k] = lst(v) if k in C.LIST_CHUNKS else v
    return out


def profile_chunks(field_description: str | None, field_name: str | None, interests: str | None,
                   career_description: str | None, career_name: str | None) -> dict[str, str]:
    """3 chunk hồ sơ (PCH) – dùng chung cho huấn luyện (build_hybrid) và phục vụ (hybrid_service), biến thể "mô tả thay
    tên" của notebook BaoCao54_Final_can_bang:
    - field: ĐỊNH NGHĨA CIP 2020 của mã ngành đã chọn (CIPDefinition); không có định nghĩa thì dùng tên;
    - career: MÔ TẢ NGHỀ O*NET của mã nghề đã chọn; chỉ khi không có mô tả (chỉ chọn nhóm SOC major) mới dùng tên;
    - interests: 'a; b' → 'a, b' (hàm lst của notebook, như chunk Skills / Prereq).
    Giá trị không thuộc danh mục (chưa có mã) phải được loại TRƯỚC khi gọi (truyền None)."""
    field = field_description if _ok(field_description) else field_name
    career = career_description if _ok(career_description) else career_name
    raw = {"field": field, "career": career, "interests": lst(str(interests)) if _ok(interests) else None}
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


def idf_from_weights(D: sp.csr_matrix) -> np.ndarray:
    """IDF của catalog đang phục vụ, khôi phục từ ma trận trọng số BM25 D = bm25_D(Cm): ô khác 0 của D trùng ô khác 0
    của Cm (idf > 0, tf > 0) nên df và số tài liệu có từ (n) đọc lại đúng như idf_(Cm)."""
    n = max(int((np.diff(D.indptr) > 0).sum()), 1)
    df = np.bincount(D.indices, minlength=D.shape[1]).astype(np.float32)
    return np.log1p((n - df + 0.5) / (df + 0.5))


def bm25_rows(tf: sp.csr_matrix, idf: np.ndarray, avgdl: float, k1: float, b: float) -> sp.csr_matrix:
    """Trọng số BM25 cho tài liệu MỚI theo thống kê của catalog (idf, độ dài TB) – cùng công thức bm25_D, không thay
    đổi trọng số của các tài liệu đã có (như transform với mô hình đã fit)."""
    tf = sp.csr_matrix(tf, dtype=np.float32)
    dl = np.asarray(tf.sum(1)).ravel()
    nrm = k1 * (1 - b + b * dl / (avgdl if avgdl > 0 else 1.0))
    D = tf.copy()
    rows = np.repeat(np.arange(tf.shape[0]), np.diff(tf.indptr))
    D.data = (idf[tf.indices] * tf.data * (k1 + 1) / (tf.data + nrm[rows])).astype(np.float32)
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


def trung_tinh(S: np.ndarray, hb: np.ndarray) -> np.ndarray:
    """Ô hồ sơ (ô 6 notebook): khóa thiếu chunk nhận điểm trung bình của từng hàng trên các khóa có chunk."""
    S = np.array(S, dtype=np.float32, copy=True)
    if not hb.all() and hb.any():
        S[:, ~hb] = S[:, hb].mean(1, keepdims=True)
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
            # như zt của notebook (ô 5): hàng hằng số → z = 0, không chia cho 1e-6. KHÁC notebook ở một điểm: ngưỡng
            # TƯƠNG ĐỐI sd ≤ 1e-6·max(1, |mean|) – hàng mà mọi ứng viên cùng giá trị fill (vd. mọi khóa đã học thiếu
            # chunk 'learn', điểm ≈ 11,4) lệch 1–2 ulp float32 sau phép nhân BLAS, sd ≈ 1e-6 → ngưỡng tuyệt đối biến
            # nhiễu làm tròn thành z = ±1 (khác nhau giữa build / phục vụ / CPU / GPU)
            tol = 1e-6 * np.maximum(1.0, np.abs(np.nan_to_num(mu, nan=0.0)))
            z = np.where(sd > tol, (x - mu) / np.maximum(np.nan_to_num(sd, nan=0.0), 1e-6), 0.0)
            z = np.nan_to_num(z, nan=0.0, posinf=0.0, neginf=0.0)
    z = np.clip(z, -C.Z_CLIP, C.Z_CLIP).astype(np.float32)
    z[seen] = -C.Z_CLIP
    return z


def ztk(S: np.ndarray, seen: np.ndarray) -> np.ndarray:
    """z theo từng người trên khóa chưa học, KHÔNG kẹp (ztk của notebook); khóa đã học = -10. NaN (không có điểm) → 0."""
    X = np.where(seen, np.nan, np.asarray(S, np.float64))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        mu = np.nanmean(X, 1, keepdims=True)
        sd = np.nanstd(X, 1, keepdims=True)
        z = np.where(sd > 1e-6, (X - mu) / np.maximum(np.nan_to_num(sd, nan=0.0), 1e-6), 0.0)
    z = np.nan_to_num(z, nan=0.0, posinf=0.0, neginf=0.0)
    z[seen] = -C.Z_CLIP
    return z.astype(np.float32)


def lam(n: np.ndarray | float, mu: float, lam_max: float = 1.0):
    """λ_u = λmax · n_u / (n_u + μ) (làm trơn Dirichlet có trần): λmax giới hạn tỉ trọng Markov kể cả khi n_u rất lớn,
    nên phần nội dung (BGE-M3 + BM25) luôn giữ ít nhất 1 − λmax. λmax = 1 → dạng gốc của notebook."""
    return lam_max * n / (n + mu)


def formula(z_markov: np.ndarray, n: np.ndarray | float, z_sem: np.ndarray, z_lex: np.ndarray, mu: float,
            beta: float, lam_max: float = 1.0) -> np.ndarray:
    """Công thức λ của mục 3b (hàm ct của notebook), thêm trần λmax (chọn trên val như μ, β)."""
    l = lam(n, mu, lam_max)
    return l * z_markov + (1 - l) * (beta * z_sem + (1 - beta) * z_lex)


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
