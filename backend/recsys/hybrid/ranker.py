"""Tầng xếp hạng thứ hai (learning-to-rank) của mô hình lai – dùng CHUNG cho huấn luyện (scripts/build_ranker.py) và
phục vụ (engine), để đặc trưng lúc học và lúc gợi ý giống hệt nhau.

Hệ thống gợi ý nhiều tầng: tầng 1 (5 thành phần CF / từ vựng / ngữ nghĩa → z) chấm MỌI khóa; tầng 2 ghép z của các
thành phần với đặc trưng NGỮ CẢNH người học × khóa mà CombSUM (cộng đều) không thấy:

  z_itemknn, z_bpr, z_ncf, z_lexical, z_semantic   điểm z tầng 1 (CombSUM = trọng số bằng nhau – trường hợp riêng)
  pop_prior        z(log(1 + số lượt đánh giá trên Coursera)) – có cho MỌI khóa, kể cả khóa chưa có lượt học trong dữ
                   liệu (tín hiệu thay CF cho khóa mới)
  rating_prior     z(điểm sao trung bình Bayes: (v·R + m·C)/(v + m), m = trung vị số lượt đánh giá, C = điểm TB catalog)
  novelty          tỉ lệ kỹ năng đạt được của khóa mà người học CHƯA có (khóa dạy lại thứ đã biết → thấp)
  n_new_skills     log(1 + số kỹ năng mới)
  prereq_cov       tỉ lệ kỹ năng đầu vào người học đã có (1 nếu khóa không yêu cầu)
  level_above      số bậc cấp độ khóa VƯỢT trình độ hiện tại (cấp độ cao nhất đã học; người mới = 0)
  level_below      số bậc cấp độ khóa THẤP hơn trình độ hiện tại
  next_in_series   khóa là bước kế tiếp của một chuỗi người học đang theo (đã học khóa liền trước)
  series_blocked   khóa giữa chuỗi mà chưa học khóa liền trước
  domain_overlap   tỉ lệ lĩnh vực con của khóa trùng lĩnh vực con các khóa đã học
  cf_known         1 nếu khóa có dữ liệu CF (có lượt học / có vector BPR-NCF), 0 nếu khóa "lạnh" (CF = 0 trung lập)

Khởi đầu lạnh của KHÓA (DropoutNet, Volkovs et al. 2017): tầng 2 học trên 178 khóa – mọi khóa đều có CF. Nếu học thẳng,
mô hình dựa nặng vào CF và KHÔNG BAO GIỜ đưa khóa chưa có lượt học lên Top-K (đo được: 0,02% khóa mới trong Top-10 so
với 35% của CombSUM). Khi học, một nửa số khóa (ngẫu nhiên) bị xóa tín hiệu CF (z = 0, cf_known = 0) → mô hình học xếp
hạng bằng nội dung khi thiếu CF; cấu hình được chọn trên CẢ kịch bản đủ CF lẫn kịch bản khóa lạnh giả lập.

Mô hình (chọn trên nửa val tách riêng, đo test một lần – scripts/build_ranker.py, docs/RANKER.md):
  - LinearRanker: hồi quy logistic trên đặc trưng chuẩn hóa (hệ số đọc được);
  - TreeRanker: cây tăng cường (HistGradientBoosting, họ GBDT / LambdaMART của hệ thống gợi ý hiện đại) với RÀNG BUỘC
    ĐƠN ĐIỆU (MONOTONE): điểm thành phần, mức đáp ứng tiên quyết, bước kế tiếp của chuỗi, độ mới của kỹ năng, điểm
    sao chỉ có thể làm điểm TĂNG; vượt trình độ, bị chặn chuỗi chỉ có thể làm điểm GIẢM → không có kết quả phi lý kiểu
    "khóa liên quan hơn bị xếp thấp hơn" do cây khớp nhiễu.
"""
from __future__ import annotations

import math

import numpy as np
import scipy.sparse as sp

COMPONENT_FEATS = ("z_itemknn", "z_bpr", "z_ncf", "z_lexical", "z_semantic")
CONTEXT_FEATS = ("pop_prior", "rating_prior", "novelty", "n_new_skills", "prereq_cov", "level_above", "level_below",
                 "next_in_series", "series_blocked", "domain_overlap", "cf_known")
CF_FEATS = ("z_itemknn", "z_bpr", "z_ncf")
FEATURES = COMPONENT_FEATS + CONTEXT_FEATS
LEVEL_RANK = {"BEGINNER": 1, "MIXED": 2, "INTERMEDIATE": 3, "ADVANCED": 4}
LEVEL_UNKNOWN = 2


def _norm(s: str) -> str:
    return " ".join(str(s).lower().split())


def _split(v) -> list[str]:
    if isinstance(v, (list, tuple)):
        return [x for x in v if isinstance(x, str) and x.strip()]
    if not isinstance(v, str):
        return []
    return [x.strip() for x in v.split(";") if x.strip()]


def _binary(rows: list[list[str]], vocab: dict[str, int]) -> sp.csr_matrix:
    r, c = [], []
    for i, xs in enumerate(rows):
        for x in {vocab[_norm(t)] for t in xs if _norm(t) in vocab}:
            r.append(i)
            c.append(x)
    return sp.csr_matrix((np.ones(len(r), np.float32), (r, c)), shape=(len(rows), len(vocab)))


def _z(v: np.ndarray, mu: float, sd: float) -> np.ndarray:
    return ((v - mu) / sd if sd > 0 else v * 0).astype(np.float32)


class ItemSide:
    """Thuộc tính tĩnh của catalog (thứ tự = vector_index).

    stats: hằng số chuẩn hóa pop_prior / rating_prior. Lúc HỌC: None → tính trên catalog huấn luyện, lưu vào
    self.stats (→ config["ranker"]["item_stats"]). Lúc PHỤC VỤ: truyền đúng stats đã lưu – KHÔNG tính lại trên catalog
    phục vụ (4.014 khóa có phân phối khác 178 khóa huấn luyện → cùng một khóa sẽ có giá trị đặc trưng khác)."""

    def __init__(self, skills, required, subdomains, levels, series, series_order, rating, rating_count,
                 stats: dict | None = None):
        n = len(skills)
        skills = [_split(x) for x in skills]
        required = [_split(x) for x in required]
        subdomains = [_split(x) for x in subdomains]
        sv = {}
        for xs in skills + required:
            for t in xs:
                sv.setdefault(_norm(t), len(sv))
        dv = {}
        for xs in subdomains:
            for t in xs:
                dv.setdefault(_norm(t), len(dv))
        self.n = n
        self.skill_vocab = sv
        self.T = _binary(skills, sv)              # kỹ năng đạt được
        self.R = _binary(required, sv)            # kỹ năng đầu vào
        self.D = _binary(subdomains, dv)          # lĩnh vực con
        self.nT = np.asarray(self.T.sum(1)).ravel()
        self.nR = np.asarray(self.R.sum(1)).ravel()
        self.nD = np.asarray(self.D.sum(1)).ravel()
        self.level = np.array([LEVEL_RANK.get(str(x).upper(), LEVEL_UNKNOWN) if isinstance(x, str) else LEVEL_UNKNOWN
                               for x in levels], np.float32)
        pos = {}
        for i, (s, o) in enumerate(zip(series, series_order)):
            if isinstance(s, str) and s and o is not None and not (isinstance(o, float) and math.isnan(o)):
                pos[(s, int(o))] = i
        self.pred = np.full(n, -1, np.int64)
        for (s, o), i in pos.items():
            j = pos.get((s, o - 1))
            if j is not None:
                self.pred[i] = j
        rc = np.array([0.0 if x is None or (isinstance(x, float) and math.isnan(x)) else float(x) for x in rating_count])
        rt = np.array([np.nan if x is None or (isinstance(x, float) and math.isnan(x)) else float(x) for x in rating])
        lp = np.log1p(rc)
        has = ~np.isnan(rt) & (rc > 0)
        if stats is None:
            m = float(np.median(rc[has])) if has.any() else 1.0
            cm = float(np.average(rt[has], weights=rc[has])) if has.any() else 0.0
            bayes = np.where(has, (rc * np.nan_to_num(rt) + m * cm) / (rc + m), cm)
            stats = {"pop_mu": float(lp.mean()), "pop_sd": float(lp.std()), "bayes_m": m, "bayes_c": cm,
                     "rate_mu": float(bayes.mean()), "rate_sd": float(bayes.std())}
        m, cm = stats["bayes_m"], stats["bayes_c"]
        bayes = np.where(has, (rc * np.nan_to_num(rt) + m * cm) / (rc + m), cm)
        self.stats = stats
        self.pop_prior = _z(lp, stats["pop_mu"], stats["pop_sd"])
        self.rating_prior = _z(bayes, stats["rate_mu"], stats["rate_sd"])


def features(Z: dict[str, np.ndarray], seen: np.ndarray, it: ItemSide,
             extra_skills: list[set[str]] | None = None, cf_known: np.ndarray | None = None) -> np.ndarray:
    """→ (U, N, F) đặc trưng; Z[comp]: (U, N) điểm z tầng 1; seen: (U, N) khóa đã học.
    extra_skills: kỹ năng hiện có ngoài khóa đã học (phục vụ: Knowledge & Skills của hồ sơ), đã chuẩn hóa chữ.
    cf_known: (N,) khóa có dữ liệu CF (mặc định: mọi khóa)."""
    U, N = seen.shape
    S = seen.astype(np.float32)
    has = (sp.csr_matrix(S) @ it.T).toarray() > 0                     # (U, V) kỹ năng đã có
    if extra_skills:
        for u, xs in enumerate(extra_skills):
            for t in xs:
                j = it.skill_vocab.get(_norm(t))
                if j is not None:
                    has[u, j] = True
    H = sp.csr_matrix(has.astype(np.float32))
    known_T = (H @ it.T.T).toarray()                                     # (U, N) số kỹ năng đạt được đã có
    known_R = (H @ it.R.T).toarray()
    new = it.nT[None] - known_T
    novelty = np.where(it.nT[None] > 0, new / np.maximum(it.nT[None], 1), 1.0)
    prereq = np.where(it.nR[None] > 0, known_R / np.maximum(it.nR[None], 1), 1.0)
    ulevel = np.where(seen.any(1), np.max(np.where(seen, it.level[None], 0), 1), 0)[:, None]
    above = np.maximum(it.level[None] - ulevel, 0)
    below = np.where(ulevel > 0, np.maximum(ulevel - it.level[None], 0), 0)
    hp = it.pred >= 0
    pred_seen = np.zeros((U, N), bool)
    pred_seen[:, hp] = seen[:, it.pred[hp]]
    nxt = pred_seen & ~seen
    blocked = hp[None] & ~pred_seen
    hd = (sp.csr_matrix(S) @ it.D).toarray() > 0
    dom = (sp.csr_matrix(hd.astype(np.float32)) @ it.D.T).toarray() / np.maximum(it.nD[None], 1)
    cols = [Z["itemknn"], Z["bpr"], Z["ncf"], Z["lexical"], Z["semantic"],
            np.broadcast_to(it.pop_prior[None], (U, N)), np.broadcast_to(it.rating_prior[None], (U, N)),
            novelty, np.log1p(np.maximum(new, 0)), prereq, above, below, nxt, blocked, dom,
            np.broadcast_to((np.ones(N) if cf_known is None else cf_known.astype(np.float32))[None], (U, N))]
    return np.stack([np.asarray(c, np.float32) for c in cols], -1)


MONOTONE = {"z_itemknn": 1, "z_bpr": 1, "z_ncf": 1, "z_lexical": 1, "z_semantic": 1, "pop_prior": 1, "rating_prior": 1,
            "novelty": 1, "n_new_skills": 1, "prereq_cov": 1, "level_above": -1, "level_below": 0,
            "next_in_series": 1, "series_blocked": -1, "domain_overlap": 1, "cf_known": 0}


def make_cold(F: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Giả lập khóa lạnh: các ô `mask` (cùng hình F[..., 0]) mất tín hiệu CF (z = 0, cf_known = 0)."""
    G = F.copy()
    for f in CF_FEATS:
        G[..., FEATURES.index(f)][mask] = 0
    G[..., FEATURES.index("cf_known")][mask] = 0
    return G


def tie_break(score: np.ndarray, stage1: np.ndarray) -> np.ndarray:
    """Điểm cây tăng cường hằng theo từng vùng (đặc trưng chia bin) → nhiều khóa hòa điểm; phá hòa bằng thứ tự tầng 1."""
    return score + 1e-6 * stage1


class TreeRanker:
    """Cây tăng cường đã huấn luyện (sklearn HistGradientBoostingClassifier) – lưu artifact joblib, kiểm sha256."""

    def __init__(self, features: list[str], model):
        self.features = list(features)
        self.model = model
        idx = {f: j for j, f in enumerate(FEATURES)}
        self.cols = [idx[f] for f in self.features]

    def score(self, F: np.ndarray) -> np.ndarray:
        shp = F.shape[:-1]
        p = self.model.predict_proba(F[..., self.cols].reshape(-1, len(self.cols)))[:, 1].reshape(shp)
        return np.log(np.clip(p, 1e-9, 1)) - np.log(np.clip(1 - p, 1e-9, 1))        # logit – cùng thang với LR

    def to_dict(self) -> dict:
        p = self.model.get_params()
        return {"type": "hgb", "features": self.features,
                "params": {k: p[k] for k in ("learning_rate", "max_iter", "max_leaf_nodes", "min_samples_leaf",
                                             "l2_regularization", "random_state")},
                "monotone": {f: MONOTONE[f] for f in self.features}, "artifact": "ranker.joblib"}


def load_ranker(d: dict | None, artifact_dir=None):
    """config["ranker"] → LinearRanker / TreeRanker (None nếu phiên bản không có tầng 2)."""
    if not d:
        return None
    if d["type"] == "logistic":
        return LinearRanker.from_dict(d)
    import joblib
    from pathlib import Path
    return TreeRanker(d["features"], joblib.load(Path(artifact_dir) / d["artifact"]))


class LinearRanker:
    """score = Σ coef_f · (x_f − mean_f) / std_f + intercept (hồi quy logistic, đặc trưng chuẩn hóa)."""

    def __init__(self, features: list[str], mean, std, coef, intercept: float):
        self.features = list(features)
        self.mean = np.asarray(mean, np.float32)
        self.std = np.asarray(std, np.float32)
        self.coef = np.asarray(coef, np.float32)
        self.intercept = float(intercept)
        idx = {f: j for j, f in enumerate(FEATURES)}
        self.cols = [idx[f] for f in self.features]

    def score(self, F: np.ndarray) -> np.ndarray:
        X = (F[..., self.cols] - self.mean) / self.std
        return X @ self.coef + self.intercept

    def to_dict(self) -> dict:
        return {"type": "logistic", "features": self.features, "mean": self.mean.tolist(), "std": self.std.tolist(),
                "coef": self.coef.tolist(), "intercept": self.intercept}

    @classmethod
    def from_dict(cls, d: dict) -> "LinearRanker":
        return cls(d["features"], d["mean"], d["std"], d["coef"], d["intercept"])


# ---------------------------------------------------------------- đa dạng hóa (MMR, Carbonell & Goldstein 1998)
DIVERSITY_CHUNKS = ("title", "skills", "learn")
MMR_POOL = 30


def item_vectors(E: dict[str, np.ndarray], HAS: dict[str, np.ndarray]) -> np.ndarray:
    """Vector nội dung của khóa cho đa dạng hóa: trung bình e5 của chunk tên + kỹ năng + mục tiêu học (có mặt), L2."""
    acc = np.zeros_like(next(iter(E.values())), dtype=np.float32)
    for k in DIVERSITY_CHUNKS:
        acc += E[k] * HAS[k][:, None]
    n = np.linalg.norm(acc, axis=1, keepdims=True)
    return (acc / np.maximum(n, 1e-9)).astype(np.float32)


def mmr(cand: list[int], rel: np.ndarray, V: np.ndarray, lam: float, k: int) -> list[int]:
    """Chọn tham lam k khóa từ `cand` (đã xếp theo điểm): argmax λ·rel' − (1−λ)·max cos(khóa, khóa đã chọn).
    rel' = điểm chuẩn hóa min–max trong `cand`. λ = 1 → giữ nguyên thứ tự điểm."""
    if lam >= 1 or len(cand) <= 1:
        return list(cand[:k])
    r = rel[cand].astype(np.float64)
    r = (r - r.min()) / (r.max() - r.min()) if r.max() > r.min() else np.ones_like(r)
    Vc = V[cand]
    sim = Vc @ Vc.T
    chosen, left = [0], list(range(1, len(cand)))
    maxsim = sim[0].copy()
    while left and len(chosen) < k:
        vals = lam * r[left] - (1 - lam) * maxsim[left]
        j = left.pop(int(np.argmax(vals)))
        chosen.append(j)
        maxsim = np.maximum(maxsim, sim[j])
    return [cand[j] for j in chosen]


def intra_list_similarity(items: list[int], V: np.ndarray) -> float:
    """Trung bình cosine giữa mọi cặp khóa trong danh sách (cao = danh sách lặp nội dung)."""
    if len(items) < 2:
        return 0.0
    S = V[items] @ V[items].T
    n = len(items)
    return float((S.sum() - np.trace(S)) / (n * (n - 1)))
