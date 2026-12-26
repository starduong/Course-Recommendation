"""Engine phục vụ **công thức λ · Markov + BGE-M3 + BM25** (BaoCao54_Final_can_bang.ipynb, mục 3b) và 4 mô hình đi kèm.

Luồng cho MỘT người học (mọi khóa chưa học là ứng viên – xếp hạng vét cạn như notebook):
 1. Lịch sử: khóa đã học sắp theo thời gian, trọng số w = 0,5^k (khóa gần nhất = 1).
 2. Markov: Markov(u, ·) = Σ_j w_j · P[j, ·], n_u = Σ_j w_j · (số lượt chuyển đi từ khóa j); P đếm trực tuyến từ bảng
    interactions → z không kẹp (ztk).
 3. Mô-đun nội dung (bước 7), mỗi họ BM25 / BGE-M3:
      54 ô = 36 ô lịch sử (chunk khóa đã học × chunk ứng viên, gộp tổng / max) + 18 ô hồ sơ (chunk hồ sơ × chunk khóa)
      → z từng ô (zt) → XGBoost LambdaMART → điểm → ztk.
 4. Lai: điểm = λ_u·Markov + (1 − λ_u)·[β·BGE-M3 + (1 − β)·BM25], λ_u = λmax·n_u / (n_u + μ) (μ, β, λmax chọn trên val).
    Người chưa có lượt chuyển nào (n_u = 0, vd. người mới) → λ = 0 → chỉ dùng nội dung.
 5. Chế độ CF: NCF (NeuMF) – người trong dữ liệu dùng vector đã học, người mới fold-in từ lịch sử. Không thuộc công thức.
 6. Luật (chỉ LOẠI, không đổi thứ tự – 13/12/2026): bỏ khóa đã học / đang ẩn / trùng tên / chưa học khóa trước trong
    chuỗi / thiếu kỹ năng đầu vào; các khóa còn lại giữ đúng thứ tự điểm giảm dần.
 7. Giải thích: đóng góp từng thành phần (trọng số của công thức × z – cộng lại đúng bằng điểm), bằng chứng Markov (tỉ lệ
    học tiếp), bằng chứng nội dung = các ô có giá trị SHAP lớn nhất của XGBoost (từ khóa chung / cosine).

Catalog lớn: ma trận chunk × chunk KHÔNG tính sẵn – mỗi request chỉ tính các hàng của khóa trong lịch sử (`pair_rows`),
giá trị fill của từng cặp đọc từ rec_model_versions.config["pair_fill"].
"""
from __future__ import annotations

import logging
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp

from . import cf as CF
from . import config as C
from . import diversity as DV
from .core import agg, formula, lam, recency_weights, trung_tinh, zt, ztk
from .markov import MarkovModel

log = logging.getLogger(__name__)


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def _tag(s: str) -> str:
    """Chuẩn hóa chủ đề / sở thích để so khớp: chủ đề Udemy là slug ('data-science') → 'data science'."""
    return _norm(s.replace("-", " ").replace("_", " "))


@dataclass
class HybridBundle:
    version: str
    method: str
    metrics: dict
    config: dict
    course_ids: list[str]
    chunk_text: dict[str, list[str]]
    HAS: dict[str, np.ndarray]
    E: dict[str, np.ndarray]                 # chunk → NI × 1024 (BGE-M3; 0 khi thiếu chunk)
    D: dict[str, sp.csr_matrix]              # chunk → NI × V trọng số BM25
    vocab: list[str]
    k1: float
    b: float
    features: dict[str, list[dict]]          # lexical / semantic → 54 ô [{side, q, d, agg, importance}] theo thứ tự đặc trưng
    content: dict[str, object]               # lexical / semantic → content.ContentModel (XGBoost)
    mu: float
    beta: float
    ncf: CF.NeuMF | None
    cf_users: dict[int, int]
    tokenizer: dict
    embedding_model: str
    pair_fill: dict[str, dict[tuple[str, str], float]] = field(default_factory=dict)
    Q: dict[str, sp.csr_matrix] = field(default_factory=dict)
    lam_max: float = 1.0                     # trần của λ (config.formula.lambda_max; 1 = không trần)

    def __post_init__(self):
        for k, Dk in self.D.items():
            q = Dk.copy().astype(np.float32)
            q.data[:] = 1
            self.Q[k] = q.tocsr()
        self.profile_keys = tuple(dict.fromkeys(f["q"] for fs in self.features.values() for f in fs if f["side"] == "profile"))
        for fam in C.CONTENT:
            have = self.pair_fill.setdefault(fam, {})
            for a in C.COURSE_KEYS:
                for b in C.COURSE_KEYS:
                    if (a, b) not in have:
                        have[(a, b)] = pair_fill_value(self, fam, a, b)
        from sklearn.feature_extraction.text import CountVectorizer
        tok = {k: (tuple(v) if isinstance(v, list) else v) for k, v in self.tokenizer.items() if k not in ("min_df", "max_df")}
        self.vectorizer = CountVectorizer(dtype=np.float32, vocabulary={t: j for j, t in enumerate(self.vocab)}, **tok)

    @property
    def n_items(self) -> int:
        return len(self.course_ids)

    @property
    def n_cf(self) -> int:
        return int(self.ncf.ig.num_embeddings) if self.ncf is not None else 0

    def raw_rows(self, fam: str, a: str, b: str, rows) -> np.ndarray:
        rows = np.asarray(rows, dtype=np.int64)
        if fam == "lexical":
            return (self.Q[a][rows] @ self.D[b].T).toarray().astype(np.float32)
        return (self.E[a][rows] @ self.E[b].T).astype(np.float32)

    def pair_rows(self, fam: str, a: str, b: str, rows) -> np.ndarray:
        """= fill(G_fam[a,b], HAS[a], HAS[b])[rows] mà không dựng cả ma trận n×n."""
        rows = np.asarray(rows, dtype=np.int64)
        G = self.raw_rows(fam, a, b, rows)
        m = self.HAS[a][rows][:, None] & self.HAS[b][None, :]
        if (~m).any():
            G[~m] = self.pair_fill[fam][(a, b)]
        return G


def pair_fill_value(B: "HybridBundle", fam: str, a: str, b: str, block: int = 512) -> float:
    ra = np.where(B.HAS[a])[0]
    hb = B.HAS[b]
    if not len(ra) or not hb.any():
        return 0.0
    tot, cnt = 0.0, 0
    for s0 in range(0, len(ra), block):
        G = B.raw_rows(fam, a, b, ra[s0:s0 + block])[:, hb]
        tot += float(G.sum(dtype=np.float64))
        cnt += G.size
    return tot / cnt


@dataclass
class CourseMeta:
    idx: int
    course_id: str
    title: str
    skills: list[str]
    required: list[str]
    domains: list[str]
    subdomains: list[str]
    series: str | None
    series_order: int | None
    prereq_source: str | None
    level: str | None
    learners: int = 0
    rating: float | None = None
    rating_count: int | None = None


@dataclass
class HybridContext:
    history: list[tuple[str, str]] = field(default_factory=list)       # (course_id, 'YYYY-MM-DD')
    profile_chunks: dict[str, str] = field(default_factory=dict)       # field / interests / career (mô tả nghề O*NET)
    profile_vecs: dict[str, np.ndarray] = field(default_factory=dict)  # BGE-M3 của từng chunk hồ sơ
    dataset_user_id: int | None = None
    interests: list[str] = field(default_factory=list)
    current_skills: list[str] = field(default_factory=list)
    career_goal: str | None = None
    cache_key: str | None = None
    field_name: str | None = None          # tên ngành CIP đã chọn – chỉ để viết câu giải thích
    profile_names: dict[str, str] = field(default_factory=dict)   # chunk (field, field_2, career…) → tên ngành / nghề

    def variants(self, h: str) -> list[str]:
        """Các chunk hồ sơ của trường h theo thứ tự lựa chọn: ["field", "field_2", …]; trường một giá trị → [h].
        Chỉ chunk có văn bản. Nhiều ngành / nghề: mỗi ô hồ sơ lấy MAX theo khóa trên các chunk này (config.py)."""
        if h not in C.MULTI_PROFILE_KEYS:
            return [h] if self.profile_chunks.get(h) else []
        ks = [k for k, t in self.profile_chunks.items() if t and C.variant_base(k)[0] == h]
        return sorted(ks, key=lambda k: C.variant_base(k)[1])


class HybridEngine:
    def __init__(self, bundle: HybridBundle, catalog: list[CourseMeta], pop: np.ndarray, markov: MarkovModel | None = None):
        if len(catalog) != bundle.n_items:
            raise ValueError(f"Catalog có {len(catalog)} khóa nhưng mô hình có {bundle.n_items}")
        self.B = bundle
        self.cat = sorted(catalog, key=lambda c: c.idx)
        for c in self.cat:
            if bundle.course_ids[c.idx] != c.course_id:
                raise ValueError(f"Lệch chỉ số khóa {c.course_id}")
        self.by_id = {c.course_id: c for c in self.cat}
        self.n = bundle.n_items
        self._pop = pop
        self._markov = markov or MarkovModel.from_counts(sp.csr_matrix((self.n, self.n), dtype=np.float32))
        self.series: dict[str, list[int]] = {}
        for c in sorted((c for c in self.cat if c.series and c.series_order), key=lambda c: (c.series, c.series_order, c.idx)):
            self.series.setdefault(c.series, []).append(c.idx)
        self.predecessor = {lst[j]: lst[j - 1] for lst in self.series.values() for j in range(1, len(lst))}
        self.req = [frozenset(_norm(x) for x in c.required if x.strip()) for c in self.cat]
        self.teach = [frozenset(_norm(x) for x in c.skills if x.strip()) for c in self.cat]
        self.div_vec = DV.item_vectors(bundle.E, bundle.HAS)
        self._fold_cache: OrderedDict[str, dict[str, np.ndarray]] = OrderedDict()
        self._lock = threading.Lock()
        log.info("Engine %s: %d khóa, %d thuật ngữ, %d / %d ô nội dung, μ=%s β=%s λmax=%s, Markov %d lượt chuyển, CF người: %d",
                 bundle.version, self.n, len(bundle.vocab), len(bundle.features["lexical"]), len(bundle.features["semantic"]),
                 bundle.mu, bundle.beta, bundle.lam_max, self._markov.n_transitions, len(bundle.cf_users))

    # ================================================================== dữ liệu trực tuyến
    def set_online(self, pop: np.ndarray, markov: MarkovModel) -> None:
        self._pop, self._markov = pop, markov       # gán tham chiếu = nguyên tử

    def set_pop(self, pop: np.ndarray) -> None:
        self._pop = pop

    @property
    def pop(self) -> np.ndarray:
        return self._pop

    @property
    def markov(self) -> MarkovModel:
        return self._markov

    # ================================================================== tính điểm
    def _history(self, ctx: HybridContext):
        # sắp theo ngày, GIỮ thứ tự đầu vào khi cùng ngày (sort ổn định) – history() trả theo (ngày, id lượt học), đúng
        # thứ tự (ngày, ord) của build_hybrid và của ma trận Markov; không phá hòa theo mã khóa
        h = sorted(((d, cid) for cid, d in ctx.history if cid in self.by_id), key=lambda x: x[0])
        idx = [self.by_id[cid].idx for _, cid in h]
        last = {i: t for t, i in enumerate(idx)}
        order = sorted(last, key=last.get)
        w = recency_weights(len(order)) if order else np.zeros(0)
        dates = {self.by_id[cid].idx: d for d, cid in h}
        return order, w, [dates[i] for i in order]

    def _pad(self, v: np.ndarray) -> np.ndarray:
        if len(v) == self.n:
            return v.astype(np.float32)
        out = np.full(self.n, np.nan, np.float32)
        out[:len(v)] = v
        return out

    def _ncf(self, ctx: HybridContext, hidx: list[int]) -> tuple[np.ndarray, str]:
        B = self.B
        if B.ncf is None:
            return np.zeros(self.n, np.float32), "none"
        if ctx.dataset_user_id is not None and ctx.dataset_user_id in B.cf_users:
            return self._pad(B.ncf.score_all([B.cf_users[ctx.dataset_user_id]])[0]), "trained"
        hcf = [i for i in hidx if i < B.n_cf]
        if not hcf:
            return np.zeros(self.n, np.float32), "none"
        key = f"{ctx.cache_key}:{','.join(map(str, sorted(hcf)))}"
        with self._lock:
            if key in self._fold_cache:
                self._fold_cache.move_to_end(key)
                return self._fold_cache[key], "fold_in"
        nl = B.config.get("cf", {}).get("ncf") or {}
        out = self._pad(CF.fold_in_ncf(B.ncf, hcf, nl.get("loss", "bce"), int(nl.get("k", 256))))
        with self._lock:
            self._fold_cache[key] = out
            while len(self._fold_cache) > 512:
                self._fold_cache.popitem(last=False)
        return out, "fold_in"

    def _cells(self, fam: str, Wd: np.ndarray, seen: np.ndarray, ctx: HybridContext, hidx: list[int], Grows: dict):
        """54 ô của một họ cho mọi khóa → (X: khóa × ô (z), rows: [(feature, z, điểm thô)])."""
        B = self.B
        Wh = Wd[:, hidx]
        feats = B.features[fam]
        X = np.zeros((self.n, len(feats)), np.float32)
        rows = []
        qvec = None
        if fam == "lexical":
            keys = [k for h in B.profile_keys for k in ctx.variants(h)]
            if keys:
                qm = B.vectorizer.transform([ctx.profile_chunks[k] for k in keys]).tocsr()
                qm.data[:] = 1
                qvec = {k: qm.getrow(j) for j, k in enumerate(keys)}
        for j, f in enumerate(feats):
            if f["side"] == "course":
                if hidx:
                    Gh = B.pair_rows(fam, f["q"], f["d"], hidx)
                    Grows[(f["q"], f["d"])] = Gh
                    S = agg(Gh, Wh, f["agg"])
                else:
                    S = np.zeros((1, self.n), np.float32)
            else:
                h, b = f["q"], f["d"]
                # một hoặc nhiều lựa chọn (ngành / nghề): điểm thô của từng lựa chọn, MAX theo khóa, rồi điền trung tính
                if fam == "lexical":
                    raws = [(qvec[k] @ B.D[b].T).toarray().astype(np.float32) for k in ctx.variants(h)]
                else:
                    raws = [(ctx.profile_vecs[k][None] @ B.E[b].T).astype(np.float32)
                            for k in ctx.variants(h) if ctx.profile_vecs.get(k) is not None]
                S = trung_tinh(np.max(np.stack(raws), 0), B.HAS[b]) if raws else np.zeros((1, self.n), np.float32)
            z = zt(S, seen)
            X[:, j] = z[0]
            rows.append((f, z[0], np.asarray(S[0], np.float32)))
        return X, rows

    def compute(self, ctx: HybridContext, need_ncf: bool = False) -> dict:
        # T: thời gian từng bước (ms) cho trang Admin › Performance; đo bằng perf_counter, không đổi kết quả tính.
        T: dict[str, float] = {}
        clock = time.perf_counter
        t = clock()
        hidx, hw, hdates = self._history(ctx)
        Wd = np.zeros((1, self.n), np.float32)
        if hidx:
            Wd[0, hidx] = hw
        seen = Wd > 0
        mk = self._markov
        s_m, n_u = mk.score(hidx, hw)
        raw = {"markov": s_m}
        T["markov_ms"] = (clock() - t) * 1000
        t = clock()
        Z = {"markov": ztk(s_m[None], seen)[0]}
        T["zscore_ms"] = (clock() - t) * 1000
        G = {"lexical": {}, "semantic": {}}
        cells, rows = {}, {}
        for fam in C.CONTENT:
            t = clock()
            Xf, rows[fam] = self._cells(fam, Wd, seen, ctx, hidx, G[fam])
            T[f"{fam}_cells_ms"] = (clock() - t) * 1000
            t = clock()
            cells[fam] = Xf
            raw[fam] = self.B.content[fam].predict(Xf)
            T[f"{fam}_xgb_ms"] = (clock() - t) * 1000
            t = clock()
            Z[fam] = ztk(raw[fam][None], seen)[0]
            T["zscore_ms"] += (clock() - t) * 1000
        t = clock()
        # z → khoảng mở (-1, 1): chia cả ba thành phần của công thức cho cùng D = max |z| (khóa chưa học) rồi nhân 0,998.
        # Cùng hệ số dương cho cả ba → λ, β và thứ tự không đổi; điểm Hybrid (trung bình có trọng số) cũng trong (-1, 1).
        blend = ("markov", *C.CONTENT)
        uns = ~seen[0]
        z_unit = max((float(np.abs(Z[c][uns]).max()) for c in blend), default=0.0) if uns.any() else 0.0
        z_scale = C.Z_DISPLAY_MAX / z_unit if z_unit > 1e-9 else 1.0
        for c in blend:
            Z[c] = (Z[c] * z_scale).astype(np.float32)
        T["zscore_ms"] += (clock() - t) * 1000
        cf_mode = "skipped"
        if need_ncf:
            t = clock()
            raw["ncf"], cf_mode = self._ncf(ctx, hidx)
            Z["ncf"] = ztk(raw["ncf"][None], seen)[0]
            T["ncf_ms"] = (clock() - t) * 1000
        lam_u = float(lam(n_u, self.B.mu, self.B.lam_max))
        return {"hidx": hidx, "hw": hw, "hdates": hdates, "Wd": Wd, "seen": seen, "raw": raw, "Z": Z, "G": G,
                "z_unit": z_unit, "z_scale": z_scale,
                "cells": cells, "rows": rows, "cf_mode": cf_mode, "pop": self._pop, "n_u": n_u, "lambda": lam_u,
                "markov_rows": (mk.P[hidx].toarray(), mk.M[hidx].toarray(), mk.t[hidx]) if hidx else None,
                "cf_cold": np.arange(self.n) >= (self.B.n_cf or self.n), "timings": T}

    def weights(self, X: dict, mode: str) -> dict[str, float]:
        """Trọng số của từng thành phần trong điểm của chế độ (công thức λ: phụ thuộc người học)."""
        if mode == "hybrid":
            l_ = X["lambda"]
            return {"markov": l_, "semantic": (1 - l_) * self.B.beta, "lexical": (1 - l_) * (1 - self.B.beta)}
        return {c: 1.0 for c in C.MODES[mode]["components"]}

    def mode_score(self, X: dict, mode: str) -> np.ndarray:
        Z, seen = X["Z"], X["seen"]
        if mode == "hybrid":
            return formula(Z["markov"], X["n_u"], Z["semantic"], Z["lexical"], self.B.mu, self.B.beta,
                           self.B.lam_max).astype(np.float32)
        comp = C.MODES[mode]["components"][0]
        s = Z[comp].copy()
        if comp == "ncf" and X["cf_cold"].any():
            s = ztk(X["raw"]["ncf"][None], seen[0][None] | X["cf_cold"][None])[0]
            s[X["cf_cold"] & ~seen[0]] = -C.Z_CLIP + 1e-3
        return s

    # ================================================================== tái xếp hạng (luật sư phạm)
    def covered_skills(self, ctx: HybridContext, hidx) -> set[str]:
        cov = {_norm(x) for x in ctx.current_skills if x.strip()}
        for j in hidx:
            cov |= self.teach[j]
        return cov

    def next_in_series(self, series: str, hist: set[int]) -> int | None:
        return next((j for j in self.series.get(series, ()) if j not in hist), None)

    def gate(self, i: int, hist: set[int], covered: set[str], hidden: set[int] | None, apply_prereq: bool) -> dict | None:
        c = self.cat[i]
        if hidden and i in hidden:
            return {"kind": "hidden", "reason": "Khóa học đang tạm ẩn khỏi hệ thống"}
        if not apply_prereq:
            return None
        # Hai điều kiện độc lập, PHẢI đáp ứng cả hai (yêu cầu 13/12/2026): (1) khóa giữa chuỗi – đã học khóa liền trước;
        # (2) kỹ năng đầu vào – kỹ năng đã có phủ đủ kỹ năng yêu cầu. Trước đây khóa trong chuỗi đã học khóa trước được
        # miễn (2) → lọt khóa thiếu kỹ năng (vd. Teach English Now! thiếu Computer Literacy).
        p = self.predecessor.get(i)
        if p is not None and p not in hist:
            first = self.next_in_series(c.series, hist)
            return {"kind": "chain", "predecessor": p, "next_step": first,
                    "reason": f"Chưa học khóa trước trong chuỗi “{c.series}” (khóa {c.series_order}): "
                              f"{self.cat[p].title}"}
        req = self.req[i]
        if req:
            missing = req - covered
            if missing and 1 - len(missing) / len(req) < C.PREREQ_MIN_COVERAGE - 1e-9:
                names = [x for x in c.required if _norm(x) in missing]
                return {"kind": "skills", "missing": names,
                        "reason": f"Chưa đáp ứng yêu cầu đầu vào: thiếu {len(names)}/{len(req)} kỹ năng "
                                  f"({', '.join(names[:4])}{'…' if len(names) > 4 else ''})"}
        return None

    def recommend(self, ctx: HybridContext, k: int = 10, mode: str = C.DEFAULT_MODE, trace: bool = False,
                  apply_prereq: bool = True, hidden: set[int] | None = None, explain_top: int | None = None,
                  explain_idx: set[int] | None = None, precomputed: dict | None = None) -> dict:
        """Top-k của một chế độ. Luật CHỈ LOẠI khóa không đủ điều kiện (đã học, ẩn, trùng tên, chưa học khóa trước trong
        chuỗi, thiếu kỹ năng đầu vào); các khóa còn lại giữ ĐÚNG thứ tự điểm giảm dần (bằng điểm → nhiều lượt học hơn
        trước). Vì vậy #1 luôn có điểm cao nhất, #2 cao thứ hai, … (yêu cầu 13/12/2026 – đã bỏ khóa thay thế, MMR và ưu
        tiên cấp độ vì chúng làm thứ hạng hiển thị khác thứ tự điểm)."""
        if mode not in C.MODES:
            raise ValueError(f"mode {mode!r} không hợp lệ")
        t0 = time.perf_counter()
        T: dict[str, float] = {}
        X = precomputed if precomputed is not None else self.compute(ctx)
        T["scoring_ms"] = (time.perf_counter() - t0) * 1000
        if precomputed is None:                          # các bước con của compute() (Markov, 54 ô, XGBoost, z)
            T.update(X.get("timings", {}))
        t1 = time.perf_counter()
        s = self.mode_score(X, mode)
        hist = set(X["hidx"])
        has_profile = any(ctx.profile_chunks.get(h) for h in self.B.profile_keys)
        pure_pop = not hist and not has_profile
        if pure_pop:
            # Tài khoản mới chưa có lịch sử lẫn hồ sơ: không có tín hiệu cá nhân → mọi điểm = 0, thứ tự chỉ còn do số
            # lượt học quyết định (phá hòa bằng độ phổ biến).
            s = np.zeros(self.n, np.float32)
        order = [int(i) for i in np.lexsort((-X["pop"], -s)) if int(i) not in hist]
        T["fusion_ms"] = (time.perf_counter() - t1) * 1000
        m = len(order)
        covered = self.covered_skills(ctx, X["hidx"])
        kept: list[tuple[int, int]] = []                 # (vị trí theo điểm, khóa)
        filtered: list[dict] = []
        titles: set[str] = set()
        counts = {"hidden": 0, "chain": 0, "skills": 0, "duplicate": 0}
        blocked_at: list[tuple[int, str]] = []
        for pos, i in enumerate(order):
            full = len(kept) >= k
            if full and not trace:
                break
            c = self.cat[i]
            g = self.gate(i, hist, covered, hidden, apply_prereq)
            if g is None and _norm(c.title) in titles:
                g = {"kind": "duplicate", "reason": "Trùng tên với một khóa đã có trong danh sách"}
            if g is None:
                if not full:
                    titles.add(_norm(c.title))
                    kept.append((pos, i))
                continue
            counts[g["kind"]] += 1
            blocked_at.append((pos, g["kind"]))
            if trace or len(filtered) < 50:            # trace: giữ đủ để bảng tab Compare không hụt dòng
                filtered.append({"idx": i, "position": pos + 1, "reason": g["reason"], "kind": g["kind"],
                                 "score": float(s[i]), "missing_skills": g.get("missing", [])[:10]})
        final = kept
        T["rerank_ms"] = (time.perf_counter() - t1) * 1000 - T["fusion_ms"]
        t2 = time.perf_counter()
        ec = self._explain_context(ctx, X, mode, [i for _, i in final])
        cnt = np.rint(np.expm1(X["pop"])).astype(np.int64)                   # số lượt học (phá hòa / tài khoản trống)
        vals = [int(cnt[i]) if pure_pop else float(s[i]) for _, i in final]
        dec = self._display_decimals(vals) if not pure_pop else 0
        items = []
        for rank, (pos, i) in enumerate(final, 1):
            if explain_top is None or rank <= explain_top or (explain_idx and i in explain_idx):
                it = self._explain(i, rank, pos, m, s, X, mode, ec)
                it["why"] = self._why(i, X, ec)
            else:
                it = {"idx": i, "course_id": self.cat[i].course_id, "rank": rank, "position_before_rerank": pos + 1,
                      "score": float(s[i])}
            it["level"] = self.cat[i].level
            held = {}
            for p_, kind in blocked_at:
                if p_ < pos:
                    held[kind] = held.get(kind, 0) + 1
            it["rerank_detail"] = {"score_rank": pos + 1, "held_back": held}
            # con số quyết định thứ hạng – giảm dần đúng theo #1, #2, … (tài khoản trống: số lượt học)
            it["display_value"] = ({"kind": "learners", "label": "lượt học", "value": vals[rank - 1],
                                    "text": self._vn(vals[rank - 1])} if pure_pop else
                                   {"kind": "score", "label": "điểm", "value": vals[rank - 1],
                                    "text": f"{vals[rank - 1]:.{dec}f}"})
            if "why" in it:
                it["why"].insert(0, self._why_score(i, rank, pos, s, X, mode, held, vals, dec, cnt, final, pure_pop))
            items.append(it)
        T["explain_ms"] = (time.perf_counter() - t2) * 1000
        T["total_ms"] = (time.perf_counter() - t0) * 1000
        T["rank_ms"] = T["total_ms"] - T["explain_ms"]   # xếp hạng, KHÔNG gồm tạo câu Why / SHAP
        comps = C.MODES[mode]["components"]
        wts = self.weights(X, mode)
        out = {
            "mode": mode, "items": items, "n_candidates": m, "n_history": len(X["hidx"]),
            "n_filtered_seen": len(X["hidx"]),
            "n_filtered_prereq": counts["chain"] + counts["skills"],
            "rerank": {"apply_prereq": apply_prereq, "prereq_min_coverage": C.PREREQ_MIN_COVERAGE,
                       "n_known_skills": len(covered), "blocked": counts, "complete_scan": bool(trace)},
            "weights": {c: round(wts[c], 4) for c in comps},
            "formula": {"mu": self.B.mu, "beta": self.B.beta, "lambda_max": self.B.lam_max, "n_u": round(X["n_u"], 3), "lambda": round(X["lambda"], 4)}
            if mode == "hybrid" else None,
            # z đã chuẩn hóa về (-1, 1): z hiển thị = z gốc · scale; z_unit = |z gốc| lớn nhất (ứng với ±0,998)
            "z_norm": {"max": C.Z_DISPLAY_MAX, "z_unit": round(float(X["z_unit"]), 4), "scale": round(float(X["z_scale"]), 6)},
            "active_components": [c for c in comps if c in X["Z"] and np.ptp(X["Z"][c][~X["seen"][0]]) > 1e-6] if m else [],
            "timings": T, "cold_start": len(X["hidx"]) == 0, "popularity_only": pure_pop, "has_profile_vector": has_profile,
            "has_profile": has_profile, "profile_chunks": [h for h in self.B.profile_keys if ctx.profile_chunks.get(h)],
            "ncf_available": X["cf_mode"] not in ("none", "skipped"), "cf_mode": X["cf_mode"],
        }
        if trace:
            out["trace"] = self._trace(X, s, mode, final, filtered, k, dec, cnt, pure_pop)
        return out

    # ================================================================== độ khớp hồ sơ
    def profile_similarity(self, ctx: HybridContext) -> np.ndarray | None:
        """Trung bình cosine BGE-M3 giữa các chunk hồ sơ có mặt và 6 chunk của khóa (khóa thiếu chunk: trung_tinh)."""
        parts = []
        for h in self.B.profile_keys:
            vs = [ctx.profile_vecs[k] for k in ctx.variants(h) if ctx.profile_vecs.get(k) is not None]
            if not vs:
                continue
            V = np.stack(vs)                                         # lựa chọn × 1024 – nhiều ngành / nghề: MAX
            for b in C.COURSE_KEYS:
                parts.append(trung_tinh((V @ self.B.E[b].T).max(0, keepdims=True).astype(np.float32), self.B.HAS[b])[0])
        return np.mean(parts, 0) if parts else None

    # ================================================================== giải thích
    def _explain_context(self, ctx: HybridContext, X: dict, mode: str, final_idx: list[int]) -> dict:
        covered = {_norm(x) for x in ctx.current_skills}
        for j in X["hidx"]:
            covered |= {_norm(x) for x in self.cat[j].skills}
        series_done: dict[str, int] = {}
        for j in X["hidx"]:
            cj = self.cat[j]
            if cj.series and cj.series_order:
                series_done[cj.series] = max(series_done.get(cj.series, 0), cj.series_order)
        career = None
        has = np.stack([self.B.HAS[b] for b in ("skills", "learn", "description")])
        for k in ctx.variants("career"):                 # nhiều mục tiêu nghề: mức khớp của nghề hợp nhất
            v = ctx.profile_vecs.get(k)
            if v is None:
                continue
            parts = [self.B.E[b] @ v for b in ("skills", "learn", "description")]
            c_k = np.nan_to_num(np.nanmean(np.where(has, np.stack(parts), np.nan).astype(np.float64), 0), nan=0.0)
            career = c_k if career is None else np.maximum(career, c_k)
        comps = C.MODES[mode]["components"]
        # SHAP của XGBoost cho các khóa cần giải thích (một lần / họ)
        shap = {}
        if final_idx:
            for fam in C.CONTENT:
                if fam in comps:
                    sv = self.B.content[fam].contributions(X["cells"][fam][final_idx])
                    shap[fam] = {i: sv[r] for r, i in enumerate(final_idx)}
        # CF: khóa đã học gần nhất trong không gian embedding khóa của NeuMF + số người học cả hai khóa (bảng interactions)
        ncf_near = {}
        hcf = [j for j in X["hidx"] if j < self.B.n_cf]
        if "ncf" in comps and final_idx and hcf:
            IE = self._ncf_item_vectors()
            sims = IE[hcf] @ IE.T                                            # |h| × n_cf
            co = self._markov.co_learners(hcf, list(final_idx))
            for c_, i in enumerate(final_idx):
                if i >= self.B.n_cf:
                    continue
                r = int(np.argmax(sims[:, i]))
                row = np.delete(sims[r], hcf[r])
                ncf_near[i] = {"from_idx": int(hcf[r]), "from_course_key": self.cat[hcf[r]].course_id, "from_course": self.cat[hcf[r]].title,
                               "embedding_cosine": round(float(sims[r, i]), 3),
                               "top_percent": max(1, round(100 * float((row > sims[r, i]).mean()))),
                               "co_learners": int(co[r, c_]), "from_learners": int(self.cat[hcf[r]].learners)}
        # Hồ sơ × khóa (BGE-M3): với mỗi chunk hồ sơ, chunk khóa gần nhất và cosine của nó – cho câu "ngành / nghề / sở
        # thích liên quan thế nào tới khóa này"
        # Nhiều ngành / nghề: lấy cặp (lựa chọn, chunk khóa) gần nhất; phần tử thứ 3 = chỉ số lựa chọn trong variants(h)
        prof_best = {}
        for h in self.B.profile_keys:
            ks = [k for k in ctx.variants(h) if ctx.profile_vecs.get(k) is not None]
            if not ks:
                continue
            S = np.stack([np.stack([np.where(self.B.HAS[b], self.B.E[b] @ ctx.profile_vecs[k], -np.inf)
                                    for b in C.COURSE_KEYS]) for k in ks]).astype(np.float32)   # lựa chọn × chunk × khóa
            prof_best[h] = self._best_over(S, ks)
        # Chế độ Lexical: mức khớp TỪ KHÓA của từng chunk hồ sơ với khóa – cùng cách engine tính ô hồ sơ BM25 (vector
        # truy vấn nhị phân × trọng số BM25 của chunk khóa), lấy chunk khóa khớp nhất
        prof_best_lex = {}
        if mode == "lexical":
            for h in self.B.profile_keys:
                ks = ctx.variants(h)
                if not ks:
                    continue
                S = []
                for k in ks:
                    q = self.B.vectorizer.transform([ctx.profile_chunks[k]]).tocsr()
                    q.data[:] = 1
                    S.append(np.stack([np.where(self.B.HAS[b], (q @ self.B.D[b].T).toarray()[0], -np.inf)
                                       for b in C.COURSE_KEYS]))
                prof_best_lex[h] = self._best_over(np.stack(S).astype(np.float32), ks)
        return {"mode": mode, "prof_best": prof_best, "prof_best_lex": prof_best_lex,
                "hist": set(X["hidx"]), "_ctx": ctx, "covered": covered, "series_done": series_done,
                "interests": {_tag(x) for x in ctx.interests if x.strip()}, "career": career,
                "profile": self.profile_similarity(ctx), "unseen": ~X["seen"][0], "shap": shap, "ncf_near": ncf_near}

    @staticmethod
    def _best_over(S: np.ndarray, keys: list[str]) -> tuple[np.ndarray, np.ndarray, list[str], np.ndarray]:
        """S: lựa chọn × chunk khóa × khóa → (điểm tốt nhất, chunk khóa tốt nhất, keys, lựa chọn tốt nhất) theo khóa."""
        by_choice = S.max(1)                                        # lựa chọn × khóa
        best_choice = by_choice.argmax(0)
        cols = np.arange(S.shape[2])
        return by_choice.max(0), S[best_choice, :, cols].argmax(1), keys, best_choice

    def _ncf_item_vectors(self) -> np.ndarray:
        """Embedding khóa của NeuMF (GMF ‖ MLP), chuẩn hóa L2 – tính một lần cho phiên bản đang phục vụ."""
        if getattr(self, "_ncf_iv", None) is None:
            g = self.B.ncf.ig.weight.detach().cpu().numpy()
            m_ = self.B.ncf.im.weight.detach().cpu().numpy()
            V = np.hstack([g / (np.linalg.norm(g, axis=1, keepdims=True) + 1e-12),
                           m_ / (np.linalg.norm(m_, axis=1, keepdims=True) + 1e-12)]).astype(np.float32)
            self._ncf_iv = V / np.sqrt(2.0)
        return self._ncf_iv

    def _pct(self, arr: np.ndarray, i: int, mask: np.ndarray) -> float:
        a = arr[mask]
        return float((a < arr[i]).mean() * 100) if a.size else 0.0

    @staticmethod
    def _top_percent(arr: np.ndarray, i: int, mask: np.ndarray) -> int | None:
        """Thứ hạng % của arr[i] trong các khóa có dữ liệu (1 = cao nhất); None nếu không có ý nghĩa (> 50%)."""
        a = arr[mask]
        if not a.size:
            return None
        top = max(1, int(np.ceil(100 * float((a > arr[i]).mean()))))
        return top if top <= 50 else None

    def _best_source(self, Gh: np.ndarray, i: int, hidx, hw, q: str) -> tuple[int, int, float] | None:
        """Khóa đã học đóng góp nhiều nhất cho ô (q → ·) của khóa i – CHỈ xét khóa nguồn có chunk q (khóa thiếu chunk chỉ
        mang giá trị fill, không phải bằng chứng). → (hàng t trong lịch sử, chỉ số khóa j, điểm G[j, i])."""
        ok = [t for t, j in enumerate(hidx) if self.B.HAS[q][j]]
        if not ok:
            return None
        t = max(ok, key=lambda t_: hw[t_] * Gh[t_, i])
        return t, hidx[t], float(Gh[t, i])

    @staticmethod
    def _literal(term: str, text: str) -> bool:
        """Cụm nhiều từ có xuất hiện liền nhau trong văn bản gốc (không vượt qua dấu câu / từ bị lọc) hay không."""
        return re.search(r"\b" + r"\s+".join(map(re.escape, term.split())) + r"\b", text) is not None

    def shared_terms(self, a_row: sp.csr_matrix, b: str, i: int, n: int = 5, q_text: str | None = None) -> list[str]:
        """Thuật ngữ chung giữa chunk truy vấn và chunk b của khóa i, sắp theo trọng số BM25 trong khóa i. Chỉ khi hiển
        thị, bỏ: thuật ngữ chứa từ khuôn mẫu (C.EVIDENCE_STOPWORDS); cụm 2 từ lặp từ hoặc không xuất hiện liền nhau
        trong văn bản gốc của cả hai chunk (cụm do tokenizer ghép qua dấu câu, vd. 'data science; deep' → 'science
        deep'); từ đơn đã nằm trong một cụm đã chọn."""
        d = self.B.D[b].getrow(i)
        w = dict(zip(d.indices, d.data))
        common = sorted(((w[t], t) for t in a_row.indices if t in w), reverse=True)
        texts = [self.B.chunk_text[b][i].lower()] + ([q_text.lower()] if q_text else [])
        out: list[str] = []
        for _, t in common:
            term = self.B.vocab[t]
            words = term.split()
            if any(x in C.EVIDENCE_STOPWORDS or len(x) < 2 or x.isdigit() for x in words):
                continue
            if len(words) > 1 and (len(set(words)) < len(words) or not all(self._literal(term, x) for x in texts)):
                continue
            if len(words) == 1 and any(term in x.split() for x in out):
                continue
            if len(words) > 1:
                out = [x for x in out if x not in words]
            out.append(term)
            if len(out) >= n:
                break
        return out

    def _snippet(self, key: str, i: int, n: int = 180) -> str:
        t = " ".join(self.B.chunk_text[key][i].split())
        return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"

    def _pair_evidence(self, fam: str, f: dict, shap_i: float, z_i: float, raw_i: float, i: int, X: dict,
                       ctx: HybridContext) -> dict | None:
        """Bằng chứng của một ô (chunk truy vấn × chunk d của khóa i). None nếu ô chỉ mang giá trị fill (khóa gợi ý hoặc
        mọi khóa nguồn thiếu chunk) – không trình bày giá trị fill như một sự trùng khớp."""
        b = f["d"]
        if not self.B.HAS[b][i]:
            return None
        ev = {"family": fam, "side": f["side"], "query_chunk": f["q"], "doc_chunk": b,
              "query_label": C.LABEL_VI[f["q"]], "doc_label": C.LABEL_VI[b], "shap": round(shap_i, 4), "importance": round(float(f.get("importance", 0.0)), 4),
              "z": round(z_i, 3), "contribution": round(shap_i, 4), "doc_snippet": self._snippet(b, i)}
        if f["side"] == "course":
            Gh = X["G"][fam][(f["q"], b)]
            src = self._best_source(Gh, i, X["hidx"], X["hw"], f["q"])
            if src is None:
                return None
            t, j, val = src
            ev.update({"from_idx": int(j), "from_course_key": self.cat[j].course_id, "from_course": self.cat[j].title, "aggregation": f["agg"],
                       "query_snippet": self._snippet(f["q"], j)})
            if fam == "lexical":
                ev.update({"bm25": round(val, 2), "terms": self.shared_terms(self.B.Q[f["q"]].getrow(j), b, i, q_text=self.B.chunk_text[f["q"]][j])})
            else:
                mask = self.B.HAS[b].copy()
                mask[j] = False
                ev.update({"cosine": round(val, 3), "top_percent": self._top_percent(Gh[t], i, mask)})
        else:
            k = self._best_variant(fam, f["q"], b, i, ctx)       # ngành / nghề khớp nhất với khóa i (nếu chọn nhiều)
            ev.update({"profile_text": ctx.profile_chunks.get(k, "")[:180], "profile_variant": k,
                       "profile_name": ctx.profile_names.get(k)})
            if fam == "lexical":
                q = self.B.vectorizer.transform([ctx.profile_chunks.get(k, "")]).tocsr()
                ev.update({"bm25": round(raw_i, 2), "terms": self.shared_terms(q, b, i, q_text=ctx.profile_chunks.get(k, ""))})
            else:
                ev["cosine"] = round(raw_i, 3)
                if k in ctx.profile_vecs:
                    ev["top_percent"] = self._top_percent(self.B.E[b] @ ctx.profile_vecs[k], i, self.B.HAS[b])
        return ev

    def _best_variant(self, fam: str, h: str, b: str, i: int, ctx: HybridContext) -> str:
        """Chunk hồ sơ (trong các lựa chọn của trường h) có điểm thô cao nhất với chunk b của khóa i – cùng phép MAX
        của ô hồ sơ trong _cells. Một lựa chọn → chính nó."""
        ks = ctx.variants(h)
        if len(ks) <= 1:
            return ks[0] if ks else h
        if fam == "lexical":
            q = self.B.vectorizer.transform([ctx.profile_chunks[k] for k in ks]).tocsr()
            q.data[:] = 1
            sc = (q @ self.B.D[b][i].T).toarray().ravel()
        else:
            sc = np.array([float(self.B.E[b][i] @ ctx.profile_vecs[k]) if ctx.profile_vecs.get(k) is not None
                           else -np.inf for k in ks])
        return ks[int(np.argmax(sc))]

    def _family_evidence(self, fam: str, i: int, X: dict, ec: dict, n: int = 2) -> list[dict]:
        """Các ô có SHAP dương lớn nhất cho khóa i (đóng góp thật của ô vào điểm XGBoost), bỏ ô không trình bày được."""
        sv = ec["shap"].get(fam, {}).get(i)
        if sv is None:
            return []
        ctx = ec["_ctx"]
        cand = []
        for j, (f, z, raw) in enumerate(X["rows"][fam]):
            if f["side"] == "profile" and not ctx.profile_chunks.get(f["q"]):
                continue
            if f["side"] == "course" and not X["hidx"]:
                continue
            if sv[j] > 0:
                cand.append((float(sv[j]), f, float(z[i]), float(raw[i])))
        cand.sort(key=lambda x: -x[0])
        tot = float(sum(x for x in sv[:-1] if x > 0)) or 1.0
        out = []
        for c, f, z_i, raw_i in cand:
            ev = self._pair_evidence(fam, f, c, z_i, raw_i, i, X, ctx)
            if ev is None or (fam == "lexical" and not ev.get("terms")):
                continue
            ev["shap_share"] = round(c / tot, 3)           # phần của ô trong tổng SHAP dương của họ
            if out and c / tot < C.EVIDENCE_MIN_SHARE:     # ô thứ 2 chỉ nêu khi đủ nặng – tránh bằng chứng 0,1% SHAP
                break
            out.append(ev)
            if len(out) >= n:
                break
        return out

    def _markov_evidence(self, i: int, X: dict) -> list[dict]:
        """Các khóa đã học dẫn tới khóa i (w_j · P[j, i] > 0, lớn nhất trước): số lượt học tiếp, xác suất, thứ hạng của
        khóa i trong các khóa được học tiếp sau j."""
        mr = X.get("markov_rows")
        if mr is None:
            return []
        P, M, t = mr
        hw = np.asarray(X["hw"])
        vals = hw * P[:, i]
        tot = float(vals.sum()) or 1.0
        out = []
        for k_, r in enumerate(np.argsort(-vals)[:C.EVIDENCE_MAX_SOURCES]):
            if vals[r] <= 0 or (k_ > 0 and vals[r] / tot < C.EVIDENCE_MIN_SHARE):
                break
            j = X["hidx"][r]
            row = M[r]
            out.append({"from_idx": int(j), "from_course_key": self.cat[j].course_id, "from_course": self.cat[j].title,
                        "transitions": int(M[r, i]), "out_transitions": int(t[r]), "probability": round(float(P[r, i]), 4),
                        "next_rank": int((row > row[i]).sum()) + 1, "n_next": int((row > 0).sum()),
                        "recency_weight": float(hw[r]), "share": round(float(vals[r]) / tot, 3),
                        "n_u": round(X["n_u"], 2), "lambda": round(X["lambda"], 4)})
        return out

    @staticmethod
    def _fmt_pct(p: float) -> str:
        return f"{p:.0%}" if p >= 0.1 else (f"{100 * p:.1f}%" if p >= 0.001 else "<0.1%")

    def _explain(self, i, rank, pos, m, s, X, mode, ec) -> dict:
        c = self.cat[i]
        Z, raw, hidx = X["Z"], X["raw"], X["hidx"]
        wts = self.weights(X, mode)
        comps = {}
        for comp in C.MODES[mode]["components"]:
            z = float(Z[comp][i])
            r_ = float(raw[comp][i]) if comp in raw else z
            comps[comp] = {"weight": round(wts[comp], 4), "raw": r_ if np.isfinite(r_) else None, "z": z,
                           "contribution": wts[comp] * z, "label": C.COMPONENT_LABELS[comp], "group": C.GROUP[comp]}
        groups: dict[str, float] = {}
        for comp, v in comps.items():
            groups[v["group"]] = groups.get(v["group"], 0.0) + v["contribution"]
        pos_sum = sum(max(0.0, v["contribution"]) for v in comps.values())
        shares = {comp: round(max(0.0, v["contribution"]) / pos_sum, 4) if pos_sum > 0 else 0.0 for comp, v in comps.items()}
        reasons = []
        if "markov" in comps and comps["markov"]["contribution"] > 0:
            for k_, ev in enumerate(self._markov_evidence(i, X)):
                reasons.append({"component": "markov", "contribution": comps["markov"]["contribution"], "order": k_,
                                "text": f"Sau “{ev['from_course']}”, {ev['transitions']:,}/{ev['out_transitions']:,} lượt "
                                        f"học tiếp ({self._fmt_pct(ev['probability'])}) chọn khóa này – đứng thứ "
                                        f"{ev['next_rank']} trong {ev['n_next']:,} khóa được học tiếp",
                                "evidence": ev})
        if "ncf" in comps and comps["ncf"]["contribution"] > 0:
            near = ec["ncf_near"].get(i)
            ev = {"z": round(comps["ncf"]["z"], 2), "models": ["ncf"], "cf_mode": X["cf_mode"], **(near or {})}
            text = (f"NCF xếp khóa này cao hơn trung bình {comps['ncf']['z']:+.2f} độ lệch chuẩn"
                    + (" (vector của bạn ước lượng từ lịch sử học – fold-in)" if X["cf_mode"] == "fold_in" else ""))
            reasons.append({"component": "ncf", "contribution": comps["ncf"]["contribution"], "order": 0, "text": text,
                            "evidence": ev})
            if near:
                top = f", thuộc top {near['top_percent']}% khóa gần nhất" if near["top_percent"] <= 50 else ""
                co = (f"; {near['co_learners']:,} người đã học cả hai khóa" if near["co_learners"] > 0 else "")
                reasons.append({"component": "ncf", "contribution": comps["ncf"]["contribution"], "order": 1,
                                "text": f"Trong không gian hành vi NCF học được, khóa này gần “{near['from_course']}” bạn "
                                        f"đã học (cosine {near['embedding_cosine']:.2f}{top}){co}",
                                "evidence": {**ev, "kind": "ncf_neighbor"}})
        for fam in C.CONTENT:
            if fam not in comps or comps[fam]["contribution"] <= 0:
                continue
            for k_, ev in enumerate(self._family_evidence(fam, i, X, ec)):
                reasons.append({"component": fam, "contribution": comps[fam]["contribution"], "order": k_,
                                "text": self._pair_text(ev), "evidence": ev})
        reasons.sort(key=lambda r: (-r["contribution"], r["order"]))
        if not reasons and abs(float(s[i])) < 1e-9:
            reasons.append({"component": "popularity", "contribution": 0.0, "order": 0,
                            "text": f"Chưa đủ dữ liệu cá nhân – khóa được nhiều người học chọn ({c.learners:,} người trong dữ liệu)",
                            "evidence": {"learners": int(c.learners)}})
        skills_norm = {_norm(x): x for x in c.skills}
        new_skills = [x for n_, x in skills_norm.items() if n_ not in ec["covered"]]
        tags = {_tag(x): x for x in c.domains + c.subdomains}
        interest_hit = [x for n_, x in tags.items() if n_ in ec["interests"]]
        missing_req = [x for x in c.required if _norm(x) not in ec["covered"]]
        career = None
        if ec["career"] is not None:
            pct = self._pct(ec["career"], i, ec["unseen"])
            career = {"cosine": float(ec["career"][i]), "percentile": pct,
                      "level": "High" if pct >= 80 else ("Medium" if pct >= 50 else "Low")}
        prof_sim = prof_pct = None
        if ec["profile"] is not None:
            prof_sim = float(ec["profile"][i])
            prof_pct = self._pct(ec["profile"], i, ec["unseen"])
        done = ec["series_done"].get(c.series) if c.series else None
        driver = max(shares, key=shares.get) if pos_sum > 0 else None
        return {
            "idx": i, "course_id": c.course_id, "rank": rank, "position_before_rerank": pos + 1, "score": float(s[i]),
            "match_percentile": float(100 * (1 - pos / max(1, m - 1))), "n_candidates": m,
            "components": comps, "groups": {g: round(v, 4) for g, v in groups.items()}, "reasons": reasons,
            "summary": {"driver": driver, "shares": shares},
            "skills_to_gain": new_skills, "interests_matched": interest_hit, "missing_prerequisite_skills": missing_req,
            "profile_similarity": prof_sim, "profile_percentile": prof_pct, "career_alignment": career,
            "context": {"next_in_series": bool(c.series and c.series_order and done is not None and c.series_order == done + 1),
                        "series": c.series, "series_order": c.series_order, "level": c.level, "n_history": len(hidx)},
        }

    # ------------------------------------------------------------------ "Why this course": câu giải thích theo tình huống
    WHY_PROFILE_LABEL = {"field": "Ngành học", "career": "Mục tiêu nghề", "interests": "Sở thích"}
    WHY_TERM_CHUNKS = ("title", "skills", "learn", "description", "syllabus")

    @staticmethod
    def _vn(x: int) -> str:
        return f"{x:,}".replace(",", ".")

    @staticmethod
    def _strength(beat: int) -> str:
        """Mức liên quan bằng chữ theo % khóa chưa học mà khóa này vượt (gần hồ sơ hơn)."""
        return ("rất sát" if beat >= 95 else "khá sát" if beat >= 80 else "có liên quan" if beat >= 50
                else "chỉ liên quan thấp")

    @staticmethod
    def _standing(arr: np.ndarray, i: int, mask: np.ndarray) -> tuple[int, int, int]:
        """Vị trí của arr[i] trong các khóa thuộc mask → (hạng, N, % khóa khác có giá trị THẤP HƠN HẲN, làm tròn xuống).
        hạng = 1 + số khóa cao hơn hẳn (bằng nhau thì chung hạng)."""
        a = arr[mask]
        n = int(a.size)
        rank = int((a > arr[i]).sum()) + 1
        beat = int(np.floor(100 * float((a < arr[i]).sum()) / max(1, n - 1)))
        return rank, n, beat

    def _profile_terms(self, h: str, i: int, ctx: HybridContext, n: int = 4) -> list[str]:
        """Từ khóa chung (BM25) giữa chunk hồ sơ h (khóa chunk, có thể là lựa chọn "field_2"…) và các chunk văn bản
        của khóa i."""
        q_text = ctx.profile_chunks.get(h, "")
        q = self.B.vectorizer.transform([q_text]).tocsr()
        out: list[str] = []
        for b in self.WHY_TERM_CHUNKS:
            if not self.B.HAS[b][i]:
                continue
            for t in self.shared_terms(q, b, i, n=n, q_text=q_text):
                if t not in out and not any(t in x.split() or x in t.split() for x in out):
                    out.append(t)
        return out[:n]

    # Câu giải thích chỉ nêu bằng chứng của các mô hình TẠO RA điểm của chế độ đang xem (yêu cầu 22/12/2026):
    #   hybrid   – Markov + BGE-M3 + BM25 (đủ mọi câu);   markov – chỉ lượt học tiếp (không câu hồ sơ / nội dung);
    #   lexical  – chỉ BM25 (từ khóa chung, mức khớp từ khóa);   semantic – chỉ BGE-M3 (cosine).
    # Câu Kỹ năng tiên quyết / Chuỗi khóa học giữ ở mọi chế độ vì luật lọc áp dụng cho mọi chế độ.
    @staticmethod
    def _uses(ec: dict, model: str) -> bool:
        return model in C.MODES[ec.get("mode", C.DEFAULT_MODE)]["components"]

    def _why_profile(self, h: str, i: int, ec: dict) -> dict:
        ctx = ec["_ctx"]
        lex, sem = self._uses(ec, "lexical"), self._uses(ec, "semantic")
        lab = self.WHY_PROFILE_LABEL[h]
        pl = ec.get("prof_best_lex", {}).get(h) if lex and not sem else None
        pb = ec["prof_best"].get(h) if sem else None
        # nhiều ngành / nghề: câu nêu lựa chọn khớp nhất với khóa này (cùng phép MAX của ô hồ sơ)
        ks = ctx.variants(h)
        src = pb if pb is not None else pl
        k = src[2][int(src[3][i])] if src is not None else (ks[0] if ks else h)
        name = (ctx.profile_names.get(k) or {"field": ctx.field_name, "career": ctx.career_goal,
                                              "interests": ", ".join(ctx.interests)}.get(h)
                or ctx.profile_chunks.get(k, "")[:60])
        kind_n = {"field": "ngành", "career": "mục tiêu nghề"}.get(h)
        among = f" – khớp nhất trong {len(ks)} {kind_n} bạn chọn" if kind_n and len(ks) > 1 else ""
        what = {"field": f"Ngành học “{name}” (định nghĩa CIP){among}", "career": f"Mục tiêu nghề “{name}” (mô tả nghề O*NET){among}",
                "interests": f"Sở thích “{name}”"}[h]
        parts = []
        ev: dict = {"profile_chunk": h, "profile_variant": k, "name": name, "n_choices": len(ks)}
        if h == "interests" and lex:          # khớp chữ của sở thích với chủ đề khóa – bằng chứng kiểu từ khóa
            tags = {_tag(x): x for x in self.cat[i].domains + self.cat[i].subdomains}
            hit = [x for n_, x in tags.items() if n_ in ec["interests"]]
            if hit:
                parts.append(f"trùng chủ đề của khóa ({', '.join(hit)})")
                ev["matched_tags"] = hit
        who = {"field": "ngành của bạn", "career": "mục tiêu nghề của bạn", "interests": "sở thích của bạn"}[h]
        if pl is not None and np.isfinite(pl[0][i]):
            best, arg = pl[0], pl[1]
            b = C.COURSE_KEYS[int(arg[i])]
            where = "tên khóa" if b == "title" else f"{C.LABEL_VI[b]} của khóa"
            if best[i] > 0:
                mask = ec["unseen"] & np.isfinite(best)
                rank, n, beat = self._standing(best, i, mask)
                # câu chỉ nêu mức bằng chữ; con số (điểm BM25, so với khóa khớp nhất) nằm ở thanh dưới câu (evidence)
                parts.append(f"{self._strength(beat)} – {where} khớp từ khóa với {who}")
                ev.update({"bm25": round(float(best[i]), 3), "bm25_max": round(float(best[mask].max()), 3),
                           "rank": rank, "n": n, "beat_percent": beat, "doc_chunk": b})
            else:
                parts.append(f"không có từ khóa chung với {who}")
                ev.update({"bm25": 0.0})
        if pb is not None and np.isfinite(pb[0][i]):
            best, arg = pb[0], pb[1]
            mask = ec["unseen"] & np.isfinite(best)
            rank, n, beat = self._standing(best, i, mask)
            b = C.COURSE_KEYS[int(arg[i])]
            where = "tên khóa" if b == "title" else f"{C.LABEL_VI[b]} của khóa"
            # câu chỉ nêu mức bằng chữ; cosine BGE-M3 hiện ở thanh dưới câu (evidence.cosine)
            parts.append(f"{self._strength(beat)} – {where} gần {who}")
            ev.update({"cosine": round(float(best[i]), 3), "rank": rank, "n": n, "beat_percent": beat, "doc_chunk": b})
        terms = self._profile_terms(k, i, ctx) if lex else []
        if terms:
            parts.append(f"từ khóa chung: {', '.join(terms)}")
            ev["terms"] = terms
        if not parts:
            parts.append("chưa tính được mức liên quan (thiếu vector hồ sơ)" if sem else "không có từ khóa chung với khóa này")
        return {"kind": h, "label": lab, "text": f"{what}: {'; '.join(parts)}.", "evidence": ev}

    def _why_history(self, i: int, X: dict, ec: dict) -> list[dict]:
        """Câu "Khóa đã học" theo chế độ: nội dung (BGE-M3 – hybrid, semantic; BM25 – lexical) + câu Markov nếu có người
        học thật sự đi từ một khóa đã học sang khóa này (hybrid, markov)."""
        hidx = X["hidx"]
        if not hidx:
            return []
        out = []
        if self._uses(ec, "semantic"):
            out += self._why_history_semantic(i, hidx)
        elif self._uses(ec, "lexical"):
            out += self._why_history_lexical(i, hidx)
        if self._uses(ec, "markov"):
            mk = self._markov_evidence(i, X)
            if mk:
                ev = mk[0]
                out.append({"kind": "history", "label": "Khóa đã học",
                            "text": f"Sau “{ev['from_course']}”, {self._vn(ev['transitions'])}/{self._vn(ev['out_transitions'])} lượt học "
                                    f"tiếp ({self._fmt_pct(ev['probability'])}) trên hệ thống đã chọn khóa này.",
                            "evidence": ev})
            elif ec.get("mode") == "markov":
                # chế độ Markov chỉ có tín hiệu này: khóa không có lượt học tiếp nào thì nói rõ vì sao vẫn vào danh sách
                out.append({"kind": "history", "label": "Khóa đã học",
                            "text": "Chưa có lượt học tiếp nào từ các khóa bạn đã học sang khóa này trên hệ thống; khóa vào "
                                    "danh sách nhờ số lượt học (các khóa cùng điểm xếp theo số lượt học).",
                            "evidence": {"transitions": 0}})
        return out

    @staticmethod
    def _sentence(s: str) -> str:
        """Kết câu bằng dấu chấm, trừ khi câu đã kết bằng dấu ba chấm (danh sách bị cắt) – tránh "…."."""
        return s if s.endswith(("…", ".")) else s + "."

    def _shared_skills(self, i: int, j: int) -> list[str]:
        return [x for x in self.cat[i].skills if _norm(x) in self.teach[j]]

    def _why_history_semantic(self, i: int, hidx: list[int]) -> list[dict]:
        """Khóa đã học gần nhất về nội dung (cosine BGE-M3 của tên + kỹ năng + mục tiêu học) + kỹ năng chung."""
        sims = self.div_vec[hidx] @ self.div_vec[i]
        r = int(np.argmax(sims))
        j = hidx[r]
        shared = self._shared_skills(i, j)
        parts = [f"nội dung gần với khóa này (cosine {float(sims[r]):.2f})"]
        if shared:
            parts.append(f"cùng kỹ năng: {', '.join(shared[:4])}{'…' if len(shared) > 4 else ''}")
        return [{"kind": "history", "label": "Khóa đã học",
                 "text": self._sentence(f"Bạn đã học “{self.cat[j].title}”: {'; '.join(parts)}"),
                 "evidence": {"from_idx": int(j), "from_course": self.cat[j].title, "cosine": round(float(sims[r]), 3),
                              "shared_skills": shared}}]

    WHY_HISTORY_LEX_CHUNKS = ("title", "skills", "learn")

    def _why_history_lexical(self, i: int, hidx: list[int]) -> list[dict]:
        """Khóa đã học chung nhiều từ khóa nhất với khóa i (BM25, cùng loại chunk: tên, kỹ năng, mục tiêu học – như câu
        nội dung BGE-M3) + từ khóa chung + kỹ năng chung."""
        sc = np.zeros(len(hidx), np.float64)
        for b in self.WHY_HISTORY_LEX_CHUNKS:
            if self.B.HAS[b][i]:
                sc += (self.B.Q[b][hidx] @ self.B.D[b][i].T).toarray().ravel()
        r = int(np.argmax(sc))
        if sc[r] <= 0:
            return [{"kind": "history", "label": "Khóa đã học",
                     "text": "Các khóa bạn đã học không có từ khóa chung với tên, kỹ năng và mục tiêu học của khóa này.",
                     "evidence": {"bm25": 0.0}}]
        j = hidx[r]
        terms: list[str] = []
        for b in self.WHY_HISTORY_LEX_CHUNKS:
            if not (self.B.HAS[b][i] and self.B.HAS[b][j]):
                continue
            for t_ in self.shared_terms(self.B.Q[b].getrow(j), b, i, n=4, q_text=self.B.chunk_text[b][j]):
                if t_ not in terms and not any(t_ in x.split() or x in t_.split() for x in terms):
                    terms.append(t_)
        shared = self._shared_skills(i, j)
        parts = [f"chung từ khóa với khóa này (điểm BM25 {float(sc[r]):.2f}"
                 + (f"; từ khóa: {', '.join(terms[:5])})" if terms else ")")]
        if shared:
            parts.append(f"cùng kỹ năng: {', '.join(shared[:4])}{'…' if len(shared) > 4 else ''}")
        return [{"kind": "history", "label": "Khóa đã học",
                 "text": self._sentence(f"Bạn đã học “{self.cat[j].title}”: {'; '.join(parts)}"),
                 "evidence": {"from_idx": int(j), "from_course": self.cat[j].title, "bm25": round(float(sc[r]), 3),
                              "terms": terms[:5], "shared_skills": shared}}]

    def _why_prereq(self, i: int, ec: dict) -> dict:
        c = self.cat[i]
        req = [x for x in dict.fromkeys(c.required) if x.strip()]
        if not req:
            return {"kind": "prereq", "label": "Kỹ năng tiên quyết", "ok": True,
                    "text": "Khóa không yêu cầu kỹ năng tiên quyết – bạn học được ngay.", "evidence": {"required": []}}
        met = [x for x in req if _norm(x) in ec["covered"]]
        miss = [x for x in req if _norm(x) not in ec["covered"]]
        head = f"Khóa yêu cầu {len(req)} kỹ năng đầu vào ({', '.join(req[:6])}{'…' if len(req) > 6 else ''})"
        if not miss:
            text = f"{head} – bạn đã đáp ứng đủ {len(req)}/{len(req)} (theo kỹ năng của các khóa bạn đã học)."
        else:
            text = (f"{head} – theo kỹ năng của các khóa bạn đã học, bạn mới đáp ứng {len(met)}/{len(req)}; còn thiếu: {', '.join(miss[:6])}"
                    f"{'…' if len(miss) > 6 else ''}.")
        return {"kind": "prereq", "label": "Kỹ năng tiên quyết", "ok": not miss, "text": text,
                "evidence": {"required": req, "met": met, "missing": miss}}

    def _why_series(self, i: int, ec: dict) -> dict | None:
        c = self.cat[i]
        lst = self.series.get(c.series or "")
        if not lst or i not in lst:
            return None
        k_, n_ = lst.index(i) + 1, len(lst)
        head = f"Khóa thứ {k_}/{n_} của chuỗi “{c.series}”"
        if k_ == 1:
            return {"kind": "series", "label": "Chuỗi khóa học", "ok": True,
                    "text": f"{head} – khóa mở đầu chuỗi, không cần học khóa trước.",
                    "evidence": {"series": c.series, "position": 1, "total": n_}}
        p = lst[k_ - 2]
        done = p in ec["hist"]
        text = (f"{head}. Khóa trước (thứ {k_ - 1}) là “{self.cat[p].title}” – "
                + ("bạn đã học, nên đủ điều kiện học khóa này." if done
                   else "bạn CHƯA học, cần học khóa đó trước khi học khóa này."))
        return {"kind": "series", "label": "Chuỗi khóa học", "ok": done, "text": text,
                "evidence": {"series": c.series, "position": k_, "total": n_, "previous_idx": int(p),
                             "previous": self.cat[p].title, "previous_learned": done}}

    WHY_SCORE_NAME = {"markov": "Markov", "lexical": "BM25", "semantic": "BGE-M3", "ncf": "NCF"}

    @staticmethod
    def _display_decimals(vals: list[float]) -> int:
        """Số chữ số thập phân để hai khóa liền nhau có điểm KHÁC nhau không hiện thành cùng một số (2 → tối đa 6)."""
        d = 2
        while d < 6 and any(round(a, d) == round(b, d) and abs(a - b) > 1e-9 for a, b in zip(vals, vals[1:])):
            d += 1
        return d

    def _score_formula(self, i: int, X: dict, mode: str, s: np.ndarray, d: int) -> str:
        """Điểm của chế độ cho khóa i, gọn: "Điểm Hybrid = 1.09" / "Điểm Markov = 2.31" (yêu cầu 20/12/2026: bỏ công
        thức chi tiết và số thành phần – phần đóng góp từng mô hình vẫn có trong evidence["contribution"])."""
        if mode == "hybrid":
            return f"Điểm Hybrid = {float(s[i]):.{d}f}"
        c_ = C.MODES[mode]["components"][0]
        raw = X["raw"][c_]
        mask = ~X["seen"][0] & np.isfinite(raw)
        if c_ == "ncf" and X["cf_cold"].any():
            if X["cf_cold"][i]:
                return f"Khóa chưa có trong mô hình NCF nên nhận điểm sàn {float(s[i]):.{d}f}"
            mask &= ~X["cf_cold"]
        sd = float(raw[mask].std())
        name = self.WHY_SCORE_NAME.get(c_, c_)
        if sd <= 1e-6:
            return (f"Điểm {name} = 0 cho mọi khóa: mô hình chưa có tín hiệu cho bạn (vd. chưa có lịch sử học), nên thứ "
                    f"tự do số lượt học quyết định")
        return f"Điểm {name} = {float(s[i]):.{d}f}"

    def _why_score(self, i: int, rank: int, pos: int, s: np.ndarray, X: dict, mode: str, held: dict,
                   vals: list, d: int, cnt: np.ndarray, final: list, pure_pop: bool) -> dict:
        """Câu đầu tiên của panel: CON SỐ quyết định thứ hạng (điểm của chế độ; tài khoản trống: số lượt học) và vị trí
        so với khóa ngay trên – danh sách luôn giảm dần theo con số này. Mẫu gọn (20/12/2026): không nêu công thức chi
        tiết, khóa ngay dưới hay số khóa bị loại (các số này vẫn nằm trong evidence)."""
        v = vals[rank - 1]
        fmt_ = (lambda x: self._vn(int(x))) if pure_pop else (lambda x: f"{x:.{d}f}")
        unit = " lượt học" if pure_pop else ""
        if pure_pop:
            head = (f"Bạn chưa có hồ sơ và lịch sử học nên điểm cá nhân của mọi khóa bằng 0; thứ tự theo số lượt học "
                    f"trên hệ thống: khóa này có {fmt_(v)} lượt học")
        else:
            head = self._score_formula(i, X, mode, s, d)
        parts = [head]
        def tie(j: int) -> str:
            return (f" – bằng nhau, khóa nhiều lượt học hơn đứng trước ({self._vn(int(cnt[final[j][1]]))} so với "
                    f"{self._vn(int(cnt[i]))} lượt)")
        if rank == 1:
            pos_txt = "cao nhất trong các khóa bạn đủ điều kiện học → xếp #1"
        else:
            prev = vals[rank - 2]
            pos_txt = (f"thấp hơn khóa #{rank - 1} ({fmt_(prev)}{unit})" if abs(prev - v) > 1e-9
                       else f"bằng khóa #{rank - 1} ({fmt_(prev)}{unit}){tie(rank - 2)}")
            pos_txt += f" → xếp #{rank}"
        parts.append(pos_txt)
        ev = {"value": v, "display": fmt_(v), "score": round(float(s[i]), 6), "score_rank": pos + 1, "final_rank": rank,
              "held_back": held, "learners": int(cnt[i])}
        if not pure_pop:
            ev["contribution"] = {c_: round(float(self.weights(X, mode)[c_] * X["Z"][c_][i]), 4)
                                  for c_ in C.MODES[mode]["components"]}
        return {"kind": "popularity" if pure_pop else "score", "label": "Phổ biến" if pure_pop else "Xếp hạng",
                "text": "; ".join(parts) + ".", "evidence": ev}

    def _why(self, i: int, X: dict, ec: dict) -> list[dict]:
        """Danh sách câu giải thích theo tình huống người học (yêu cầu 13/12/2026):
        (câu đầu tiên – Xếp hạng / Phổ biến – do _why_score thêm trong recommend, vì cần các khóa liền kề)
        - mỗi trường hồ sơ đã điền (ngành / mục tiêu nghề / sở thích) → đúng 1 câu liên hệ trường đó với khóa;
        - có lịch sử học → câu về khóa đã học liên quan nhất (+ câu Markov nếu có lượt học tiếp thật);
        - LUÔN có 1 câu kỹ năng tiên quyết (đã đáp ứng chưa); khóa thuộc chuỗi → 1 câu vị trí trong chuỗi + khóa trước."""
        ctx = ec["_ctx"]
        out: list[dict] = []
        filled = [h for h in self.B.profile_keys if ctx.profile_chunks.get(h)]
        if self._uses(ec, "lexical") or self._uses(ec, "semantic"):      # Markov không dùng hồ sơ
            for h in ("field", "career", "interests"):
                if h in filled:
                    out.append(self._why_profile(h, i, ec))
        out += self._why_history(i, X, ec)
        out.append(self._why_prereq(i, ec))
        sr = self._why_series(i, ec)
        if sr:
            out.append(sr)
        return out

    @staticmethod
    def _pair_text(ev: dict) -> str:
        dl = ev["doc_label"]
        top = f", thuộc top {ev['top_percent']}% khóa gần nhất" if ev.get("top_percent") else ""
        if ev["family"] == "lexical":
            terms = ", ".join(ev["terms"][:4])
            if ev["side"] == "course":
                return f"Từ khóa chung giữa {ev['query_label']} của “{ev['from_course']}” và {dl} của khóa này: {terms}"
            return f"{_cap(ev['query_label'])} của bạn khớp từ khóa trong {dl} của khóa này: {terms}"
        if ev["side"] == "course":
            return (f"{_cap(dl)} của khóa này gần nghĩa với {ev['query_label']} của “{ev['from_course']}” "
                    f"(cosine {ev['cosine']:.2f}{top})")
        return f"{_cap(ev['query_label'])} của bạn gần nghĩa với {dl} của khóa này (cosine {ev['cosine']:.2f}{top})"

    # ================================================================== vết xếp hạng (tab Compare)
    def _trace(self, X, s, mode, final, filtered, k, dec, cnt, pure_pop):
        """Vết xếp hạng (bảng "λ formula · z-score blend" ở tab Compare) – cùng phép tính với danh sách gợi ý và câu
        "Xếp hạng" của panel Why: mọi khóa chưa học theo ĐÚNG thứ tự duyệt của recommend (điểm giảm dần, bằng điểm →
        nhiều lượt học hơn), từ vị trí 1 đến khóa cuối của Top-K, không cắt giữa chừng. Khóa được chọn mang đúng hạng #r
        của danh sách; khóa bị loại mang lý do. z / trọng số / đóng góp chỉ gồm các thành phần của chế độ (Hybrid: Markov,
        BGE-M3, BM25); điểm hiển thị cùng số chữ số thập phân với panel Why (tài khoản trống: số lượt học)."""
        hist = set(X["hidx"])
        comps = C.MODES[mode]["components"]
        wts = self.weights(X, mode)
        final_rank = {i: r for r, (_, i) in enumerate(final, 1)}
        filt = {f["idx"]: f for f in filtered}
        order = [int(i) for i in np.lexsort((-X["pop"], -s)) if int(i) not in hist]
        # đến khóa cuối của Top-K; chưa chọn được khóa nào (mọi khóa bị loại) → 20 khóa đầu để thấy lý do
        end = final[-1][0] + 1 if final else min(len(order), max(20, k))
        fmt_ = (lambda i: self._vn(int(cnt[i]))) if pure_pop else (lambda i: f"{float(s[i]):.{dec}f}")   # noqa: E731
        table = []
        for pos, i in enumerate(order[:end]):
            f = filt.get(i)
            table.append({"idx": i, "position": pos + 1, "course_id": self.cat[i].course_id, "title": self.cat[i].title,
                          "score": float(s[i]), "display": fmt_(i), "learners": int(cnt[i]),
                          "z": {c_: float(X["Z"][c_][i]) for c_ in comps},
                          "contribution": {c_: float(wts[c_] * X["Z"][c_][i]) for c_ in comps},
                          "level": self.cat[i].level, "final_rank": final_rank.get(i),
                          "status": "selected" if i in final_rank else ("filtered" if f else "below_cutoff"),
                          "filter_kind": f["kind"] if f else None, "filter_reason": f["reason"] if f else None})
        return {"ranking": table, "decimals": None if pure_pop else dec,
                "filtered": [{**f, "title": self.cat[f["idx"]].title, "course_id": self.cat[f["idx"]].course_id}
                             for f in filtered]}

_WS = re.compile(r"\s+")
