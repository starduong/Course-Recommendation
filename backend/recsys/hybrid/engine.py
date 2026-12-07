"""Engine phục vụ **Lai CombSUM · CF + từ vựng + ngữ nghĩa** và 3 mô hình đi kèm (CF, từ vựng, ngữ nghĩa).

Luồng cho MỘT người học (mọi khóa chưa học là ứng viên – xếp hạng vét cạn như notebook):
 1. Lịch sử: khóa đã học sắp theo thời gian, trọng số 0,5^k (khóa gần nhất = 1).
 2. CF: ItemKNN (W·S), BPR-MF, NCF (người trong dữ liệu: vector đã học; người mới: fold-in từ lịch sử).
    (Markov bậc 1 của notebook đã bỏ theo yêu cầu 07/12/2026.)
 3. Từ vựng: 36 ô BM25 chunk khóa đã học × chunk ứng viên (gộp tổng / max theo cấu hình đã chọn trên val)
    + ô chunk hồ sơ × chunk ứng viên → z từng ô → Σ coef·z (hồi quy logistic) → z.
 4. Ngữ nghĩa: như 3 với cosine e5-base-v2.
 5. CombSUM: z(Σ z của 5 thành phần) cho lai; z(Σ 3 CF) cho mô hình CF.
 6. Lọc: khóa đã học, khóa đang ẩn, chưa học khóa liền trước trong chuỗi (spec_prev), trùng tên.
 7. Giải thích: đóng góp từng thành phần + bằng chứng: khóa đã học liên quan, số người học cùng,
    cặp chunk đóng góp lớn nhất (từ khóa chung / cosine) – mọi con số lấy đúng từ phép tính xếp hạng.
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
from .core import agg, fill, recency_weights, zt

log = logging.getLogger(__name__)


def _cap(s: str) -> str:
    """Viết hoa chữ đầu, giữ nguyên phần còn lại (vd. 'mô tả nghề O*NET')."""
    return s[:1].upper() + s[1:]


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


@dataclass
class HybridBundle:
    version: str
    method: str
    metrics: dict
    config: dict
    course_ids: list[str]
    chunk_text: dict[str, list[str]]
    HAS: dict[str, np.ndarray]
    E: dict[str, np.ndarray]                 # chunk → NI × 768 (0 khi thiếu chunk)
    D: dict[str, sp.csr_matrix]              # chunk → NI × V trọng số BM25
    vocab: list[str]
    k1: float
    b: float
    features: dict[str, list[dict]]          # lexical / semantic → [{side, q, d, agg, coef, fill}]
    bpr: CF.BPR | None
    ncf: CF.NeuMF | None
    cf_users: dict[int, int]
    tokenizer: dict
    embedding_model: str
    # tính lúc nạp
    Q: dict[str, sp.csr_matrix] = field(default_factory=dict)
    G: dict[str, dict[tuple[str, str], np.ndarray]] = field(default_factory=dict)

    def __post_init__(self):
        for k, Dk in self.D.items():
            q = Dk.copy().astype(np.float32)
            q.data[:] = 1
            self.Q[k] = q.tocsr()
        keys = list(C.COURSE_KEYS)
        self.G = {
            "lexical": {(a, b): fill((self.Q[a] @ self.D[b].T).toarray().astype(np.float32), self.HAS[a], self.HAS[b])
                        for a in keys for b in keys},
            "semantic": {(a, b): fill(self.E[a] @ self.E[b].T, self.HAS[a], self.HAS[b]) for a in keys for b in keys},
        }
        from sklearn.feature_extraction.text import CountVectorizer
        tok = {k: (tuple(v) if isinstance(v, list) else v) for k, v in self.tokenizer.items() if k not in ("min_df", "max_df")}
        self.vectorizer = CountVectorizer(dtype=np.float32, vocabulary={t: j for j, t in enumerate(self.vocab)}, **tok)

    @property
    def n_items(self) -> int:
        return len(self.course_ids)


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


@dataclass
class HybridContext:
    history: list[tuple[str, str]] = field(default_factory=list)       # (course_id, 'YYYY-MM-DD')
    profile_chunks: dict[str, str] = field(default_factory=dict)       # field / career / interests / career_desc
    profile_vecs: dict[str, np.ndarray] = field(default_factory=dict)  # e5 của từng chunk hồ sơ
    dataset_user_id: int | None = None
    interests: list[str] = field(default_factory=list)
    current_skills: list[str] = field(default_factory=list)
    career_goal: str | None = None
    cache_key: str | None = None    # khóa cache fold-in (người + lịch sử)


class HybridEngine:
    def __init__(self, bundle: HybridBundle, catalog: list[CourseMeta], S: np.ndarray, pop: np.ndarray, co: np.ndarray):
        if len(catalog) != bundle.n_items:
            raise ValueError(f"Catalog có {len(catalog)} khóa nhưng mô hình có {bundle.n_items}")
        self.B = bundle
        self.cat = sorted(catalog, key=lambda c: c.idx)
        for c in self.cat:
            if bundle.course_ids[c.idx] != c.course_id:
                raise ValueError(f"Lệch chỉ số khóa {c.course_id}")
        self.by_id = {c.course_id: c for c in self.cat}
        self.n = bundle.n_items
        self.cfm = (S, pop, co)     # snapshot CF trực tuyến – thay NGUYÊN KHỐI (set_cf), mỗi request đọc một lần
        pos = {(c.series, c.series_order): c.idx for c in self.cat if c.series and c.series_order}
        self.predecessor = {c.idx: pos.get((c.series, c.series_order - 1)) for c in self.cat
                            if c.prereq_source == "spec_prev" and c.series and c.series_order and c.series_order > 1}
        self.predecessor = {k: v for k, v in self.predecessor.items() if v is not None}
        self._fold_cache: OrderedDict[str, dict[str, np.ndarray]] = OrderedDict()
        self._lock = threading.Lock()
        log.info("Hybrid engine %s: %d khóa, %d thuật ngữ, %d ô từ vựng / %d ô ngữ nghĩa, CF người: %d",
                 bundle.version, self.n, len(bundle.vocab), len(bundle.features["lexical"]),
                 len(bundle.features["semantic"]), len(bundle.cf_users))

    # ================================================================== CF trực tuyến
    def set_cf(self, S: np.ndarray, pop: np.ndarray, co: np.ndarray) -> None:
        self.cfm = (S, pop, co)   # gán một tuple = nguyên tử: request đang chạy giữ snapshot cũ của nó

    @property
    def pop(self) -> np.ndarray:
        return self.cfm[1]

    # ================================================================== tính điểm
    def _history(self, ctx: HybridContext):
        h = sorted((d, cid) for cid, d in ctx.history if cid in self.by_id)
        idx = [self.by_id[cid].idx for _, cid in h]
        # một khóa học nhiều lần: giữ lần gần nhất
        last = {i: t for t, i in enumerate(idx)}
        order = sorted(last, key=last.get)
        w = recency_weights(len(order)) if order else np.zeros(0)
        dates = {self.by_id[cid].idx: d for d, cid in h}
        return order, w, [dates[i] for i in order]

    def _cf_latent(self, ctx: HybridContext, hidx: list[int]) -> tuple[dict[str, np.ndarray], str]:
        B = self.B
        if ctx.dataset_user_id is not None and ctx.dataset_user_id in B.cf_users:
            u = [B.cf_users[ctx.dataset_user_id]]
            return {"bpr": B.bpr.score_all(u)[0], "ncf": B.ncf.score_all(u)[0]}, "trained"
        if not hidx or B.bpr is None:
            return {"bpr": np.zeros(self.n, np.float32), "ncf": np.zeros(self.n, np.float32)}, "none"
        key = f"{ctx.cache_key}:{','.join(map(str, sorted(hidx)))}"
        with self._lock:
            if key in self._fold_cache:
                self._fold_cache.move_to_end(key)
                return self._fold_cache[key], "fold_in"
        out = {"bpr": CF.fold_in_bpr(B.bpr, hidx), "ncf": CF.fold_in_ncf(B.ncf, hidx)}
        with self._lock:
            self._fold_cache[key] = out
            while len(self._fold_cache) > 512:
                self._fold_cache.popitem(last=False)
        return out, "fold_in"

    def _family(self, fam: str, Wd: np.ndarray, seen: np.ndarray, ctx: HybridContext):
        """→ (z của họ, chi tiết từng ô: [(feature, z_row)]) – Σ coef·z rồi chuẩn hóa z (logreg của notebook)."""
        B = self.B
        rows, total = [], np.zeros((1, self.n), np.float32)
        qvec = None
        if fam == "lexical":
            texts = [ctx.profile_chunks.get(h, "") for h in C.PROFILE_KEYS]
            qm = B.vectorizer.transform(texts).tocsr()
            qm.data[:] = 1
            qvec = {h: qm.getrow(j) for j, h in enumerate(C.PROFILE_KEYS)}
        for f in B.features[fam]:
            if f["side"] == "course":
                S = agg(B.G[fam][(f["q"], f["d"])], Wd, f["agg"])
            else:
                h, b = f["q"], f["d"]
                has_q = bool(ctx.profile_chunks.get(h))
                if fam == "lexical":
                    S = (qvec[h] @ B.D[b].T).toarray().astype(np.float32) if has_q else np.zeros((1, self.n), np.float32)
                else:
                    v = ctx.profile_vecs.get(h)
                    has_q = has_q and v is not None
                    S = (v[None] @ B.E[b].T).astype(np.float32) if has_q else np.zeros((1, self.n), np.float32)
                m = np.array([has_q])[:, None] & B.HAS[b][None, :]
                if (~m).any():
                    S = S.copy()
                    S[~m] = f["fill"] if f["fill"] is not None else (S[m].mean() if m.any() else 0.0)
            z = zt(S, seen)
            rows.append((f, z[0], S[0]))
            total += f["coef"] * z
        return zt(total, seen), rows

    def compute(self, ctx: HybridContext) -> dict:
        hidx, hw, hdates = self._history(ctx)
        Wd = np.zeros((1, self.n), np.float32)
        if hidx:
            Wd[0, hidx] = hw
        seen = Wd > 0
        latent, cf_mode = self._cf_latent(ctx, hidx)
        S, pop, co = self.cfm
        raw = {"itemknn": (Wd @ S)[0], "bpr": latent["bpr"], "ncf": latent["ncf"]}
        Z = {k: zt(v[None], seen)[0] for k, v in raw.items()}
        zl, lex_rows = self._family("lexical", Wd, seen, ctx)
        zs, sem_rows = self._family("semantic", Wd, seen, ctx)
        Z["lexical"], Z["semantic"] = zl[0], zs[0]
        return {"hidx": hidx, "hw": hw, "hdates": hdates, "Wd": Wd, "seen": seen, "raw": raw, "Z": Z,
                "rows": {"lexical": lex_rows, "semantic": sem_rows}, "cf_mode": cf_mode, "cfm": (S, pop, co)}

    @staticmethod
    def mode_score(Z: dict[str, np.ndarray], seen: np.ndarray, mode: str) -> np.ndarray:
        comps = C.MODES[mode]["components"]
        if len(comps) == 1:
            return Z[comps[0]]
        return zt(np.sum([Z[c] for c in comps], 0)[None], seen)[0]

    # ================================================================== gợi ý
    def recommend(self, ctx: HybridContext, k: int = 10, mode: str = C.DEFAULT_MODE, insights: bool = False,
                  apply_prereq: bool = True, hidden: set[int] | None = None) -> dict:
        if mode not in C.MODES:
            raise ValueError(f"mode {mode!r} không hợp lệ")
        t0 = time.perf_counter()
        T: dict[str, float] = {}
        X = self.compute(ctx)
        T["scoring_ms"] = (time.perf_counter() - t0) * 1000
        t1 = time.perf_counter()
        s = self.mode_score(X["Z"], X["seen"], mode)
        hist = set(X["hidx"])
        # thứ tự: điểm giảm dần; hòa điểm (vd. người mới chưa có dữ liệu) → khóa phổ biến hơn trước
        order = [int(i) for i in np.lexsort((-X["cfm"][1], -s)) if int(i) not in hist]
        T["fusion_ms"] = (time.perf_counter() - t1) * 1000
        m = len(order)
        kept, filtered, titles = [], [], set()
        for pos, i in enumerate(order):
            c = self.cat[i]
            reason = None
            if hidden and i in hidden:
                reason = "Khóa học đang tạm ẩn khỏi hệ thống"
            elif apply_prereq and i in self.predecessor and self.predecessor[i] not in hist:
                reason = f"Chưa học khóa trước trong chuỗi “{c.series}”: {self.cat[self.predecessor[i]].title}"
            elif _norm(c.title) in titles:
                reason = "Trùng lặp với một khóa đã có trong danh sách"
            if reason:
                if len(filtered) < 50:
                    filtered.append({"idx": i, "position": pos + 1, "reason": reason, "score": float(s[i])})
                continue
            titles.add(_norm(c.title))
            kept.append((pos, i))
            if len(kept) >= k and not insights:
                break
        t2 = time.perf_counter()
        ec = self._explain_context(ctx, X)
        items = [self._explain(i, rank, pos, m, s, X, mode, ec) for rank, (pos, i) in enumerate(kept[:k], 1)]
        T["explain_ms"] = (time.perf_counter() - t2) * 1000
        T["total_ms"] = (time.perf_counter() - t0) * 1000
        comps = C.MODES[mode]["components"]
        has_profile = any(ctx.profile_chunks.get(h) for h in C.PROFILE_KEYS)
        out = {
            "mode": mode, "items": items, "n_candidates": m, "n_history": len(X["hidx"]),
            "n_filtered_seen": len(X["hidx"]),
            "n_filtered_prereq": sum(1 for f in filtered if f["reason"].startswith("Chưa học")),
            "weights": {c: 1.0 for c in comps},
            "active_components": [c for c in comps if np.ptp(X["Z"][c][~X["seen"][0]]) > 1e-6] if m else [],
            "timings": T, "cold_start": len(X["hidx"]) == 0, "has_profile_vector": has_profile,
            "has_profile": has_profile, "profile_chunks": [h for h in C.PROFILE_KEYS if ctx.profile_chunks.get(h)],
            "ncf_available": X["cf_mode"] != "none", "cf_mode": X["cf_mode"],
        }
        if insights:
            out["insights"] = self._insights(ctx, X, s, mode, kept, filtered, k)
        return out

    # ================================================================== giải thích
    def _explain_context(self, ctx: HybridContext, X: dict) -> dict:
        covered = {_norm(x) for x in ctx.current_skills}
        for j in X["hidx"]:
            covered |= {_norm(x) for x in self.cat[j].skills}
        series_done: dict[str, int] = {}
        for j in X["hidx"]:
            cj = self.cat[j]
            if cj.series and cj.series_order:
                series_done[cj.series] = max(series_done.get(cj.series, 0), cj.series_order)
        career = None
        for h in ("career_desc", "career"):
            v = ctx.profile_vecs.get(h)
            if v is not None and ctx.profile_chunks.get(h):
                parts = [self.B.E[b] @ v for b in ("skills", "learn", "description")]
                has = np.stack([self.B.HAS[b] for b in ("skills", "learn", "description")])
                career = (np.where(has, np.stack(parts), np.nan)).astype(np.float64)
                career = np.nan_to_num(np.nanmean(career, 0), nan=0.0)
                break
        prof = None
        sem_prof = [(f, z, raw) for f, z, raw in X["rows"]["semantic"] if f["side"] == "profile" and ctx.profile_chunks.get(f["q"])]
        if sem_prof:
            prof = np.sum([f["coef"] * z for f, z, _ in sem_prof], 0)
        return {"_ctx": ctx, "covered": covered, "series_done": series_done,
                "interests": {_norm(x) for x in ctx.interests if x.strip()}, "career": career, "profile": prof,
                "unseen": ~X["seen"][0]}

    def _pct(self, arr: np.ndarray, i: int, mask: np.ndarray) -> float:
        a = arr[mask]
        return float((a < arr[i]).mean() * 100) if a.size else 0.0

    def _best_source(self, G: np.ndarray, i: int, hidx, hw) -> tuple[int | None, float]:
        if not hidx:
            return None, 0.0
        vals = np.array([hw[t] * G[j, i] for t, j in enumerate(hidx)])
        t = int(np.argmax(vals))
        return hidx[t], float(G[hidx[t], i])

    def shared_terms(self, a_row: sp.csr_matrix, b: str, i: int, n: int = 5) -> list[str]:
        """Thuật ngữ có trong chunk truy vấn VÀ chunk b của khóa i, xếp theo trọng số BM25 của khóa i."""
        d = self.B.D[b].getrow(i)
        w = dict(zip(d.indices, d.data))
        common = sorted(((w[t], t) for t in a_row.indices if t in w), reverse=True)
        out: list[str] = []
        for _, t in common:
            term = self.B.vocab[t]
            words = term.split()
            if len(words) == 1 and any(term in x.split() for x in out):
                continue                                   # đã có trong một cụm 2 từ
            if len(words) > 1:
                out = [x for x in out if x not in words]   # cụm 2 từ thay cho các từ đơn của nó
            out.append(term)
            if len(out) >= n:
                break
        return out

    def _snippet(self, key: str, i: int, n: int = 150) -> str:
        t = " ".join(self.B.chunk_text[key][i].split())
        return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"

    def _pair_evidence(self, fam: str, f: dict, z_i: float, raw_i: float, i: int, X: dict, ctx: HybridContext) -> dict:
        b = f["d"]
        ev = {"family": fam, "side": f["side"], "query_chunk": f["q"], "doc_chunk": b,
              "query_label": C.LABEL_VI[f["q"]], "doc_label": C.LABEL_VI[b], "coef": round(f["coef"], 4),
              "z": round(z_i, 3), "contribution": round(f["coef"] * z_i, 4), "doc_snippet": self._snippet(b, i)}
        if f["side"] == "course":
            j, val = self._best_source(self.B.G[fam][(f["q"], b)], i, X["hidx"], X["hw"])
            if j is None:
                return ev
            ev.update({"from_course_key": self.cat[j].course_id, "from_course": self.cat[j].title,
                       "aggregation": f["agg"]})
            if fam == "lexical":
                ev.update({"bm25": round(val, 2), "terms": self.shared_terms(self.B.Q[f["q"]].getrow(j), b, i)})
            else:
                ev.update({"cosine": round(val, 3), "query_snippet": self._snippet(f["q"], j)})
        else:
            h = f["q"]
            ev["profile_text"] = ctx.profile_chunks.get(h, "")[:160]
            if fam == "lexical":
                q = self.B.vectorizer.transform([ctx.profile_chunks.get(h, "")]).tocsr()
                ev.update({"bm25": round(raw_i, 2), "terms": self.shared_terms(q, b, i)})
            else:
                col = self.B.E[b] @ ctx.profile_vecs[h] if h in ctx.profile_vecs else None
                ev["cosine"] = round(raw_i, 3)
                if col is not None:
                    ev["top_percent"] = max(1, round(100 - self._pct(col, i, self.B.HAS[b])))
        return ev

    def _family_evidence(self, fam: str, i: int, X: dict, ctx: HybridContext, n: int = 2) -> list[dict]:
        cand = []
        for f, z, raw in X["rows"][fam]:
            if f["side"] == "profile" and not ctx.profile_chunks.get(f["q"]):
                continue
            if f["side"] == "course" and not X["hidx"]:
                continue
            c = f["coef"] * float(z[i])
            if c > 0:
                cand.append((c, f, float(z[i]), float(raw[i])))
        cand.sort(key=lambda x: -x[0])
        out = []
        for c, f, z_i, raw_i in cand:
            ev = self._pair_evidence(fam, f, z_i, raw_i, i, X, ctx)
            if fam == "lexical" and not ev.get("terms"):
                continue           # không có từ khóa chung cụ thể → không dùng làm bằng chứng
            out.append(ev)
            if len(out) >= n:
                break
        return out

    def _explain(self, i, rank, pos, m, s, X, mode, ec) -> dict:
        c = self.cat[i]
        Z, raw, hidx, hw = X["Z"], X["raw"], X["hidx"], X["hw"]
        comps = {}
        for comp in C.MODES[mode]["components"]:
            z = float(Z[comp][i])
            comps[comp] = {"weight": 1.0, "raw": float(raw[comp][i]) if comp in raw else z, "z": z, "contribution": z,
                           "label": C.COMPONENT_LABELS[comp], "group": C.GROUP[comp]}
        groups: dict[str, float] = {}
        for comp, v in comps.items():
            groups[v["group"]] = groups.get(v["group"], 0.0) + v["contribution"]
        reasons = []
        if "itemknn" in comps and comps["itemknn"]["contribution"] > 0:
            j, sim = self._best_source(X["cfm"][0], i, hidx, hw)
            if j is not None and sim > 0:
                n_both = int(X["cfm"][2][j, i])
                reasons.append({"component": "itemknn", "contribution": comps["itemknn"]["contribution"],
                                "text": f"{n_both:,} người học cả “{self.cat[j].title}” và khóa này (độ tương đồng cosine {sim:.2f})",
                                "evidence": {"from_course": self.cat[j].title, "from_course_key": self.cat[j].course_id,
                                             "co_learners": n_both, "cosine": round(sim, 3)}})
        latent = [x for x in ("bpr", "ncf") if x in comps and comps[x]["contribution"] > 0]
        if latent:
            zmax = max(comps[x]["z"] for x in latent)
            reasons.append({"component": max(latent, key=lambda x: comps[x]["z"]),
                            "contribution": sum(comps[x]["contribution"] for x in latent),
                            "text": f"Mô hình nhân tố ẩn ({' + '.join(C.COMPONENT_LABELS[x] for x in latent)}): người học có "
                                    f"lịch sử giống bạn thường chọn khóa này (cao hơn trung bình {zmax:+.2f} độ lệch chuẩn)"
                                    + (" – vector của bạn được ước lượng từ lịch sử học (fold-in)" if X["cf_mode"] == "fold_in" else ""),
                            "evidence": {"z": round(zmax, 2), "models": latent, "cf_mode": X["cf_mode"]}})
        for fam in ("lexical", "semantic"):
            if fam not in comps or comps[fam]["contribution"] <= 0:
                continue
            evs = self._family_evidence(fam, i, X, ec["_ctx"])
            for k_, ev in enumerate(evs):
                reasons.append({"component": fam, "contribution": comps[fam]["contribution"] * (1 if k_ == 0 else 0.5),
                                "text": self._pair_text(ev), "evidence": ev})
        reasons.sort(key=lambda r: -r["contribution"])
        if not reasons and float(s[i]) == 0.0:
            # không thành phần nào có tín hiệu (chưa có lịch sử, chưa có hồ sơ) → thứ tự theo độ phổ biến (tie-break)
            reasons.append({"component": "popularity", "contribution": 0.0,
                            "text": f"Chưa đủ dữ liệu cá nhân – khóa được nhiều người học chọn ({c.learners:,} người trong dữ liệu)",
                            "evidence": {"learners": int(c.learners)}})

        skills_norm = {_norm(x): x for x in c.skills}
        new_skills = [x for n_, x in skills_norm.items() if n_ not in ec["covered"]]
        tags = {_norm(x): x for x in c.domains + c.subdomains}
        interest_hit = [x for n_, x in tags.items() if n_ in ec["interests"]]
        missing_req = [x for x in c.required if _norm(x) not in ec["covered"]]
        career = None
        if ec["career"] is not None:
            pct = self._pct(ec["career"], i, np.ones(self.n, bool))
            career = {"cosine": float(ec["career"][i]), "percentile": pct,
                      "level": "Cao" if pct >= 80 else ("Trung bình" if pct >= 50 else "Thấp")}
        prof_sim = prof_pct = None
        if ec["profile"] is not None:
            prof_sim = float(ec["profile"][i])
            prof_pct = self._pct(ec["profile"], i, ec["unseen"])
        done = ec["series_done"].get(c.series) if c.series else None
        return {
            "idx": i, "course_id": c.course_id, "rank": rank, "position_before_rerank": pos + 1, "score": float(s[i]),
            "match_percentile": float(100 * (1 - pos / max(1, m - 1))),
            "components": comps, "groups": {g: round(v, 4) for g, v in groups.items()}, "reasons": reasons,
            "skills_to_gain": new_skills, "interests_matched": interest_hit, "missing_prerequisite_skills": missing_req,
            "profile_similarity": prof_sim, "profile_percentile": prof_pct, "career_alignment": career,
            "context": {"next_in_series": bool(c.series and c.series_order and done is not None and c.series_order == done + 1),
                        "series": c.series, "series_order": c.series_order, "level": c.level, "n_history": len(hidx)},
        }

    @staticmethod
    def _pair_text(ev: dict) -> str:
        dl = ev["doc_label"]
        if ev["family"] == "lexical":
            terms = ", ".join(ev["terms"][:4])
            if ev["side"] == "course":
                return f"Từ khóa chung giữa {ev['query_label']} của “{ev['from_course']}” và {dl} của khóa này: {terms}"
            return f"{_cap(ev['query_label'])} của bạn khớp từ khóa trong {dl} của khóa này: {terms}"
        if ev["side"] == "course":
            return (f"{_cap(dl)} của khóa này gần nghĩa với {ev['query_label']} của “{ev['from_course']}” "
                    f"(cosine {ev['cosine']:.2f})")
        top = f", thuộc top {ev['top_percent']}% khóa" if ev.get("top_percent") else ""
        return f"{_cap(ev['query_label'])} của bạn gần nghĩa với {dl} của khóa này (cosine {ev['cosine']:.2f}{top})"

    # ================================================================== insights (Technical Demo)
    def _insights(self, ctx, X, s, mode, kept, filtered, k):
        unseen = ~X["seen"][0]
        comps = C.MODES[mode]["components"]

        def top(arr, n=10):
            a = np.where(unseen, arr, -np.inf)
            return [{"idx": int(i), "course_id": self.cat[i].course_id, "title": self.cat[i].title, "value": float(arr[i])}
                    for i in np.argsort(-a)[:n] if np.isfinite(a[i])]

        stats = {}
        for c_ in C.COMPONENTS:
            v = X["Z"][c_][unseen]
            r = (X["raw"][c_] if c_ in X["raw"] else X["Z"][c_])[unseen]
            stats[c_] = {"label": C.COMPONENT_LABELS[c_], "group": C.GROUP[c_], "weight": 1.0 if c_ in comps else 0.0,
                         "active": bool(v.size and np.ptp(v) > 1e-6), "mean": float(r.mean()) if r.size else 0.0,
                         "std": float(r.std()) if r.size else 0.0, "min": float(r.min()) if r.size else 0.0,
                         "max": float(r.max()) if r.size else 0.0, "top": top(X["Z"][c_], 5)}
        kept_set = {i for _, i in kept[:k]}
        order = [int(i) for i in np.lexsort((-X["cfm"][1], -s)) if unseen[i]][:max(20, k + 5)]
        filt = {f["idx"]: f["reason"] for f in filtered}
        table = [{"idx": i, "course_id": self.cat[i].course_id, "title": self.cat[i].title, "score": float(s[i]),
                  "z": {c_: float(X["Z"][c_][i]) for c_ in C.COMPONENTS},
                  "contribution": {c_: float(X["Z"][c_][i]) for c_ in comps},
                  "status": "selected" if i in kept_set else ("filtered" if i in filt else "below_cutoff"),
                  "filter_reason": filt.get(i)} for i in order]
        fusion = {}
        for fam in ("lexical", "semantic"):
            rows = sorted(X["rows"][fam], key=lambda r: -abs(r[0]["coef"]))
            fusion[fam] = [{"side": f["side"], "query": f["q"], "doc": f["d"], "query_label": C.LABEL[f["q"]],
                            "doc_label": C.LABEL[f["d"]], "agg": f["agg"], "coef": round(f["coef"], 4),
                            "active": bool(np.ptp(z[unseen]) > 1e-6) if unseen.any() else False} for f, z, _ in rows]
        prof_sem = [(f, z) for f, z, _ in X["rows"]["semantic"] if f["side"] == "profile" and ctx.profile_chunks.get(f["q"])]
        hist_sem = [(f, z) for f, z, _ in X["rows"]["semantic"] if f["side"] == "course"]
        part = lambda rows: np.sum([f["coef"] * z for f, z in rows], 0) if rows else None  # noqa: E731
        pp, hp = part(prof_sem), part(hist_sem) if X["hidx"] else None
        return {
            "learner_representation": {
                "profile_chunks": [{"key": h, "label": C.LABEL[h], "text": ctx.profile_chunks.get(h, ""),
                                    "has_vector": h in ctx.profile_vecs} for h in C.PROFILE_KEYS],
                "model": self.B.embedding_model, "vector_dim": C.SEM_DIM, "cf_mode": X["cf_mode"],
                "history": [{"idx": j, "course_id": self.cat[j].course_id, "title": self.cat[j].title, "date": d,
                             "recency_weight": float(w)} for j, w, d in zip(X["hidx"], X["hw"], X["hdates"])],
            },
            "retrieval": {"note": "Tập ứng viên là toàn bộ khóa chưa học (xếp hạng vét cạn như notebook).",
                          "by_profile": top(pp) if pp is not None else [], "by_history_semantic": top(hp) if hp is not None else []},
            "components": stats, "fusion": fusion, "ranking": table,
            "filtered": [{**f, "title": self.cat[f["idx"]].title, "course_id": self.cat[f["idx"]].course_id}
                         for f in filtered[:20]],
            "model_version": self.B.version,
        }


_WS = re.compile(r"\s+")
