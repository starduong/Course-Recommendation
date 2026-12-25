"""Markov bậc 1 (BaoCao54_Final_can_bang.ipynb, ô 21 và ô 25).

Lượt chuyển: hai khóa LIỀN NHAU trong lịch sử của một người (sắp theo ngày, rồi thứ tự ghi) → đếm M[a, b].
  P = M / Σ_b M[a, b]            (xác suất học tiếp b sau a)
  Markov(u, i) = Σ_j w_j · P[j, i]          (w_j = 0,5^k, khóa gần nhất nặng nhất – như W của notebook)
  n_u          = Σ_j w_j · Σ_b M[j, b]      (số lượt người đi trước học tiếp từ các khóa u đã học – dùng cho λ_u)

Lúc phục vụ, M đếm trực tuyến từ bảng interactions (mọi lượt "đã học"), dựng lại khi có lượt học mới.
Lúc đánh giá (build_hybrid), M chỉ gồm lượt chuyển xảy ra TRƯỚC quý của khóa cần đoán (như notebook).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import scipy.sparse as sp


def transitions(df: pd.DataFrame) -> pd.DataFrame:
    """df: u, i, ngay (+ ord để phá hòa cùng ngày) → bảng lượt chuyển a → b kèm ngày của khóa b (cột d)."""
    cols = ["u", "ngay"] + (["ord"] if "ord" in df else [])
    h = df.sort_values(cols, kind="stable").reset_index(drop=True)
    nx = h.groupby("u").i.shift(-1)
    m = nx.notna()
    return pd.DataFrame({"a": h.i[m].values.astype(np.int64), "b": nx[m].astype(np.int64).values,
                         "d": pd.to_datetime(h.groupby("u").ngay.shift(-1)[m]).values})


def count_matrix(a: np.ndarray, b: np.ndarray, n: int) -> sp.csr_matrix:
    return sp.csr_matrix((np.ones(len(a), np.float32), (a, b)), shape=(n, n), dtype=np.float32)


@dataclass
class MarkovModel:
    M: sp.csr_matrix                 # số lượt chuyển a → b
    t: np.ndarray                    # Σ_b M[a, b]
    P: sp.csr_matrix                 # M / t (hàng không có lượt chuyển = 0)
    n_transitions: int
    U: sp.csc_matrix | None = None   # người × khóa (nhị phân) – chỉ để GIẢI THÍCH (số người học cả hai khóa), không xếp hạng

    @classmethod
    def from_counts(cls, M: sp.csr_matrix, U: sp.csc_matrix | None = None) -> "MarkovModel":
        M = M.tocsr().astype(np.float32)
        t = np.asarray(M.sum(1)).ravel().astype(np.float32)
        P = (sp.diags(1.0 / np.maximum(t, 1.0)) @ M).tocsr().astype(np.float32)
        return cls(M=M, t=t, P=P, n_transitions=int(M.sum()), U=U)

    @classmethod
    def from_history(cls, df: pd.DataFrame, n_items: int) -> "MarkovModel":
        q = transitions(df)
        uc = pd.factorize(df.u)[0]
        U = sp.csc_matrix((np.ones(len(df), np.float32), (uc, df.i.values.astype(np.int64))),
                          shape=(int(uc.max()) + 1 if len(uc) else 0, n_items))
        U.data[:] = 1                    # (người, khóa) lặp → vẫn 1
        return cls.from_counts(count_matrix(q.a.values, q.b.values, n_items), U)

    @classmethod
    def from_sequences(cls, u: np.ndarray, i: np.ndarray, n_items: int) -> "MarkovModel":
        """Như from_history nhưng không qua pandas (lúc phục vụ, 25/12/2026): u, i ĐÃ sắp theo (người, ngày, id) ngay
        trong SQL → lượt chuyển = hai dòng liền nhau của cùng một người. Cho ra đúng M, t, P, U như from_history
        (test_hybrid.py::test_markov_from_sequences_matches_pandas) mà nhanh hơn ~10 lần vì không dựng đối tượng ngày /
        DataFrame cho từng dòng."""
        u = np.asarray(u, np.int64)
        i = np.asarray(i, np.int64)
        same = u[1:] == u[:-1]
        M = count_matrix(i[:-1][same], i[1:][same], n_items)
        uc = np.unique(u, return_inverse=True)[1].ravel() if len(u) else np.zeros(0, np.int64)
        U = sp.csc_matrix((np.ones(len(i), np.float32), (uc, i)),
                          shape=(int(uc.max()) + 1 if len(uc) else 0, n_items))
        U.data[:] = 1
        return cls.from_counts(M, U)

    def co_learners(self, a: list[int], b: list[int]) -> np.ndarray:
        """|a| × |b|: số người đã học cả khóa a[r] lẫn khóa b[c] (đếm trên bảng interactions)."""
        if self.U is None or not a or not b:
            return np.zeros((len(a), len(b)), np.int64)
        return np.asarray((self.U[:, a].T @ self.U[:, b]).toarray(), np.int64)

    def score(self, hidx: list[int], w: np.ndarray) -> tuple[np.ndarray, float]:
        """(Markov(u, ·) cho mọi khóa, n_u) từ lịch sử hidx với trọng số gần đây w."""
        n_items = self.P.shape[0]
        if not hidx:
            return np.zeros(n_items, np.float32), 0.0
        w = np.asarray(w, np.float32)
        s = np.asarray(w @ self.P[hidx].toarray(), np.float32).ravel()
        return s, float(w @ self.t[hidx])
