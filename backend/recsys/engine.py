"""AI Recommendation Engine – pipeline đầy đủ cho một người học.

1. Learner representation   : lịch sử (trọng số gần đây) + vector hồ sơ BGE-M3
2. Course representation    : embedding BGE-M3 của khóa học (artifact)
3. Semantic retrieval       : cosine(hồ sơ, khóa) và cosine(lịch sử, khóa); tập ứng viên = mọi khóa chưa học
4. Personalized scoring     : 6 thành phần của notebook (BM25, BGE, Hồ sơ, NCF, Chuyển tiếp, Phổ biến)
5. Collaborative filtering  : NCF (NeuMF) + Chuyển tiếp
6. Ensemble                 : z-score theo người + tổng có trọng số (cấu hình 'lai tat ca')
7. Re-ranking               : loại khóa đã học, chưa đủ khóa trước trong chuỗi, trùng lặp
8. Explanation              : đóng góp từng thành phần + bằng chứng tính từ dữ liệu
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp
from sklearn.feature_extraction.text import CountVectorizer

from . import config as C
from .artifacts import Artifacts
from .components import ensemble, recency_weights

log = logging.getLogger(__name__)


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def split_list(s: str | None) -> list[str]:
    if not s or not isinstance(s, str):
        return []
    return [x.strip() for x in s.split(";") if x.strip()]


@dataclass
class CourseMeta:
    idx: int
    course_id: str
    title: str
    text: str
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
class UserContext:
    history: list[tuple[str, str]] = field(default_factory=list)   # (course_id, 'YYYY-MM-DD')
    profile_text: str = ""
    profile_vec: np.ndarray | None = None
    career_goal: str | None = None
    career_vec: np.ndarray | None = None
    dataset_user_id: int | None = None
    interests: list[str] = field(default_factory=list)
    current_skills: list[str] = field(default_factory=list)


class RecommenderEngine:
    def __init__(self, art: Artifacts, catalog: list[CourseMeta]):
        if len(catalog) != art.n_items:
            raise ValueError(f"Catalog có {len(catalog)} khóa nhưng artifact có {art.n_items}")
        for c in catalog:
            if art.course_ids[c.idx] != c.course_id:
                raise ValueError(f"Lệch chỉ số khóa {c.course_id}")
        self.art = art
        self.cat = sorted(catalog, key=lambda c: c.idx)
        self.by_id = {c.course_id: c for c in self.cat}
        self.n = art.n_items
        # khóa liền trước trong cùng chuỗi (chỉ với nguồn tiên quyết 'spec_prev' có cấu trúc rõ ràng)
        pos = {(c.series, c.series_order): c.idx for c in self.cat if c.series and c.series_order}
        self.predecessor = {c.idx: pos.get((c.series, c.series_order - 1)) for c in self.cat
                            if c.prereq_source == "spec_prev" and c.series and c.series_order and c.series_order > 1}
        self.predecessor = {k: v for k, v in self.predecessor.items() if v is not None}
        # BM25 cho tìm kiếm từ khóa (đối chứng) – cùng cấu hình tách từ / k1 / b như notebook
        self._vec = CountVectorizer(dtype=np.float32, **C.BM25_VECTORIZER)
        Cnt = self._vec.fit_transform([c.text for c in self.cat]).tocsr()
        df = np.bincount(Cnt.indices, minlength=Cnt.shape[1]).astype(np.float32)
        idf = np.log1p((Cnt.shape[0] - df + 0.5) / (df + 0.5))
        dl = np.asarray(Cnt.sum(1)).ravel()
        norm_ = C.BM25_K1 * (1 - C.BM25_B + C.BM25_B * dl / dl.mean())
        rows_ = np.repeat(np.arange(Cnt.shape[0]), np.diff(Cnt.indptr))
        D = Cnt.copy()
        D.data = (idf[D.indices] * Cnt.data * (C.BM25_K1 + 1) / (Cnt.data + norm_[rows_])).astype(np.float32)
        self._bm25_D = D.T.tocsr()
        log.info("Engine sẵn sàng: %d khóa, %d ràng buộc khóa trước", self.n, len(self.predecessor))

    # ------------------------------------------------------------------ tìm kiếm
    def semantic_search(self, qvec: np.ndarray, k: int, mask: np.ndarray | None = None):
        sims = self.art.E @ qvec.astype(np.float32)
        s = sims.copy()
        if mask is not None:
            s[~mask] = -np.inf
        order = [int(i) for i in np.argsort(-s) if np.isfinite(s[i])][:k]
        return [(i, float(sims[i])) for i in order]

    def keyword_search(self, query: str, k: int, mask: np.ndarray | None = None):
        q = self._vec.transform([query]).tocsr()
        q.data[:] = 1
        s = np.asarray((q @ self._bm25_D).todense()).ravel().astype(np.float32)
        if mask is not None:
            s[~mask] = -np.inf
        order = [int(i) for i in np.argsort(-s) if np.isfinite(s[i]) and s[i] > 0][:k]
        return [(i, float(s[i])) for i in order]

    # ------------------------------------------------------------------ gợi ý
    def _history(self, ctx: UserContext):
        h = [(d, cid) for cid, d in ctx.history if cid in self.by_id]
        h.sort()  # như notebook: sắp theo (ngày, courseId)
        idx = [self.by_id[cid].idx for _, cid in h]
        w = recency_weights(len(idx)) if idx else np.zeros(0)
        return idx, w, [d for d, _ in h]

    def raw_scores(self, ctx: UserContext) -> tuple[dict[str, np.ndarray], np.ndarray, list, np.ndarray, list]:
        idx, w, dates = self._history(ctx)
        Wd = np.zeros((1, self.n), np.float32)
        if idx:
            Wd[0, idx] = w
        seen = Wd > 0
        a = self.art
        raw = {
            "bm25": Wd @ a.G_bm25,
            "bge": Wd @ a.G_bge,
            "ho_so": (ctx.profile_vec[None] @ a.E.T) if ctx.profile_vec is not None else np.zeros((1, self.n), np.float32),
            "chuyen": Wd @ a.P_trans,
            "pho_bien": a.pop[None].copy(),
        }
        if a.ncf is not None and ctx.dataset_user_id is not None and ctx.dataset_user_id in a.ncf_users:
            # notebook lưu điểm NCF dạng float16 rồi đổi lại float32
            raw["ncf"] = a.ncf.score_all([a.ncf_users[ctx.dataset_user_id]]).astype(np.float16).astype(np.float32)
        else:
            raw["ncf"] = np.zeros((1, self.n), np.float32)
        return {c: np.asarray(v, np.float32) for c, v in raw.items()}, seen, idx, w, dates

    def recommend(self, ctx: UserContext, k: int = 10, weights: dict[str, float] | None = None,
                  insights: bool = False, apply_prereq: bool = True, hidden: set[int] | None = None) -> dict:
        t0 = time.perf_counter()
        T: dict[str, float] = {}
        weights = {c: float(v) for c, v in (weights or C.ENSEMBLE.active).items() if v > 0}
        raw, seen, hidx, hw, hdates = self.raw_scores(ctx)
        T["scoring_ms"] = (time.perf_counter() - t0) * 1000
        t1 = time.perf_counter()
        S, Z = ensemble(raw, seen, weights)
        T["ensemble_ms"] = (time.perf_counter() - t1) * 1000
        t2 = time.perf_counter()
        s = S[0]
        hist_set = set(hidx)
        unseen_order = [int(i) for i in np.argsort(-s, kind="stable") if int(i) not in hist_set]
        m = len(unseen_order)

        kept, filtered, titles = [], [], set()
        for pos, i in enumerate(unseen_order):
            c = self.cat[i]
            reason = None
            if hidden and i in hidden:
                reason = "Khóa học đang tạm ẩn khỏi hệ thống"
            elif apply_prereq and i in self.predecessor and self.predecessor[i] not in hist_set:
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
        T["rerank_ms"] = (time.perf_counter() - t2) * 1000

        t3 = time.perf_counter()
        expl_ctx = self._explain_context(ctx, raw, hidx, hw)
        items = []
        for rank, (pos, i) in enumerate(kept[:k], 1):
            items.append(self._explain(i, rank, pos, m, s, raw, Z, weights, hidx, hw, expl_ctx))
        T["explain_ms"] = (time.perf_counter() - t3) * 1000
        T["total_ms"] = (time.perf_counter() - t0) * 1000

        out = {
            "items": items,
            "n_candidates": m,
            "n_history": len(hidx),
            "n_filtered_seen": len(hidx),
            "n_filtered_prereq": sum(1 for f in filtered if f["reason"].startswith("Chưa học")),
            "weights": weights,
            "active_components": [c for c in weights if not np.allclose(raw[c], raw[c].flat[0])],
            "timings": T,
            "cold_start": len(hidx) == 0,
            "has_profile_vector": ctx.profile_vec is not None,
            "ncf_available": bool(raw["ncf"].any()),
        }
        if insights:
            out["insights"] = self._insights(ctx, raw, Z, S, seen, weights, hidx, hw, hdates, kept, filtered, k)
        return out

    # ------------------------------------------------------------------ giải thích
    def _explain_context(self, ctx: UserContext, raw, hidx, hw):
        covered = {_norm(x) for x in ctx.current_skills}
        for j in hidx:
            covered |= {_norm(x) for x in self.cat[j].skills}
        career = (self.art.E @ ctx.career_vec) if ctx.career_vec is not None else None
        series_done: dict[str, int] = {}
        for j in hidx:
            cj = self.cat[j]
            if cj.series and cj.series_order:
                series_done[cj.series] = max(series_done.get(cj.series, 0), cj.series_order)
        return {
            "covered": covered,
            "series_done": series_done,
            "interests": {_norm(x) for x in ctx.interests if x.strip()},
            "career": career,
            "profile": raw["ho_so"][0] if ctx.profile_vec is not None else None,
        }

    @staticmethod
    def _pct(arr: np.ndarray, i: int) -> float:
        return float((arr < arr[i]).mean() * 100)

    def _explain(self, i, rank, pos, m, s, raw, Z, weights, hidx, hw, ec) -> dict:
        c = self.cat[i]
        comps = {}
        for comp, wt in weights.items():
            z = float(Z[comp][0, i])
            comps[comp] = {"weight": wt, "raw": float(raw[comp][0, i]), "z": z, "contribution": wt * z,
                           "label": C.COMPONENT_LABELS.get(comp, comp), "group": C.COMPONENT_GROUP.get(comp)}
        reasons = []

        def best_hist(G):
            if not hidx:
                return None, 0.0
            vals = np.array([hw[t] * G[j, i] for t, j in enumerate(hidx)])
            t = int(np.argmax(vals))
            return hidx[t], float(G[hidx[t], i])

        if "chuyen" in comps and comps["chuyen"]["contribution"] > 0:
            j, p = best_hist(self.art.P_trans)
            if j is not None and p > 0:
                reasons.append({"component": "chuyen", "contribution": comps["chuyen"]["contribution"],
                                "text": f"{p * 100:.1f}% người học “{self.cat[j].title}” học tiếp ngay khóa này",
                                "evidence": {"from_course": self.cat[j].title, "transition_pct": round(p * 100, 1)}})
        if "ncf" in comps and comps["ncf"]["contribution"] > 0:
            reasons.append({"component": "ncf", "contribution": comps["ncf"]["contribution"],
                            "text": f"Những người học có lịch sử tương tự bạn thường chọn khóa này "
                                    f"(NCF cao hơn trung bình {comps['ncf']['z']:+.2f} độ lệch chuẩn)",
                            "evidence": {"z": round(comps["ncf"]["z"], 2)}})
        if "bge" in comps and comps["bge"]["contribution"] > 0:
            j, sim = best_hist(self.art.G_bge)
            if j is not None:
                reasons.append({"component": "bge", "contribution": comps["bge"]["contribution"],
                                "text": f"Nội dung gần về ngữ nghĩa với khóa bạn đã học “{self.cat[j].title}” (cosine {sim:.3f})",
                                "evidence": {"similar_to": self.cat[j].title, "cosine": round(sim, 3),
                                             "z": round(comps["bge"]["z"], 2)}})
        if "bm25" in comps and comps["bm25"]["contribution"] > 0:
            j, sc = best_hist(self.art.G_bm25)
            if j is not None:
                reasons.append({"component": "bm25", "contribution": comps["bm25"]["contribution"],
                                "text": f"Chia sẻ nhiều thuật ngữ chuyên môn với “{self.cat[j].title}” (BM25 {sc:.1f})",
                                "evidence": {"similar_to": self.cat[j].title, "bm25": round(sc, 1),
                                             "z": round(comps["bm25"]["z"], 2)}})
        profile_sim = profile_pct = None
        if ec["profile"] is not None:
            profile_sim, profile_pct = float(ec["profile"][i]), self._pct(ec["profile"], i)
            if "ho_so" in comps and comps["ho_so"]["contribution"] > 0:
                reasons.append({"component": "ho_so", "contribution": comps["ho_so"]["contribution"],
                                "text": f"Tương đồng ngữ nghĩa với User Profile của bạn: cosine {profile_sim:.3f} "
                                        f"(cao hơn {profile_pct:.0f}% khóa học)",
                                "evidence": {"cosine": round(profile_sim, 3), "percentile": round(profile_pct),
                                             "z": round(comps["ho_so"]["z"], 2)}})
        if "pho_bien" in comps and comps["pho_bien"]["contribution"] > 0:
            reasons.append({"component": "pho_bien", "contribution": comps["pho_bien"]["contribution"],
                            "text": f"Được nhiều người học lựa chọn ({c.learners:,} người trong dữ liệu)",
                            "evidence": {"learners": int(c.learners)}})
        reasons.sort(key=lambda r: -r["contribution"])

        skills_norm = {_norm(x): x for x in c.skills}
        new_skills = [x for n_, x in skills_norm.items() if n_ not in ec["covered"]]
        tags = {_norm(x): x for x in c.domains + c.subdomains}
        interest_hit = [x for n_, x in tags.items() if n_ in ec["interests"]]
        missing_req = [x for x in c.required if _norm(x) not in ec["covered"]]

        career = None
        if ec["career"] is not None:
            pct = self._pct(ec["career"], i)
            career = {"cosine": float(ec["career"][i]), "percentile": pct,
                      "level": "Cao" if pct >= 80 else ("Trung bình" if pct >= 50 else "Thấp")}
        done = ec["series_done"].get(c.series) if c.series else None
        next_in_series = bool(c.series and c.series_order and done is not None and c.series_order == done + 1)
        return {
            "idx": i, "course_id": c.course_id, "rank": rank, "position_before_rerank": pos + 1,
            "score": float(s[i]),
            "match_percentile": float(100 * (1 - pos / max(1, m - 1))),
            "components": comps, "reasons": reasons,
            "skills_to_gain": new_skills,
            "interests_matched": interest_hit, "missing_prerequisite_skills": missing_req,
            "profile_similarity": profile_sim, "profile_percentile": profile_pct, "career_alignment": career,
            # cờ ngữ cảnh cho tầng diễn đạt (LLM) – chỉ mô tả, không tham gia tính điểm
            "context": {"next_in_series": next_in_series, "series": c.series, "series_order": c.series_order,
                        "level": c.level, "n_history": len(hidx)},
        }

    # ------------------------------------------------------------------ insights cho Technical Demo
    def _insights(self, ctx, raw, Z, S, seen, weights, hidx, hw, hdates, kept, filtered, k):
        unseen = ~seen[0]
        def top(arr, n=10):
            a = np.where(unseen, arr, -np.inf)
            return [{"idx": int(i), "course_id": self.cat[i].course_id, "title": self.cat[i].title,
                     "value": float(arr[i])} for i in np.argsort(-a)[:n] if np.isfinite(a[i])]
        comp_stats = {}
        for c_, wt in weights.items():
            v = raw[c_][0][unseen]
            comp_stats[c_] = {"label": C.COMPONENT_LABELS.get(c_, c_), "group": C.COMPONENT_GROUP.get(c_),
                              "weight": wt, "active": bool(v.size and not np.allclose(v, v[0])),
                              "mean": float(v.mean()) if v.size else 0.0, "std": float(v.std()) if v.size else 0.0,
                              "min": float(v.min()) if v.size else 0.0, "max": float(v.max()) if v.size else 0.0,
                              "top": top(raw[c_][0], 5)}
        kept_set = {i for _, i in kept[:k]}
        order = [int(i) for i in np.argsort(-S[0], kind="stable") if unseen[i]][:max(20, k + 5)]
        filt = {f["idx"]: f["reason"] for f in filtered}
        table = [{"idx": i, "course_id": self.cat[i].course_id, "title": self.cat[i].title,
                  "score": float(S[0, i]),
                  "z": {c_: float(Z[c_][0, i]) for c_ in weights},
                  "contribution": {c_: float(weights[c_] * Z[c_][0, i]) for c_ in weights},
                  "status": "selected" if i in kept_set else ("filtered" if i in filt else "below_cutoff"),
                  "filter_reason": filt.get(i)} for i in order]
        pv = ctx.profile_vec
        return {
            "learner_representation": {
                "profile_text": ctx.profile_text,
                "vector_dim": int(pv.shape[0]) if pv is not None else 0,
                "vector_norm": float(np.linalg.norm(pv)) if pv is not None else 0.0,
                "vector_preview": [float(x) for x in pv[:16]] if pv is not None else [],
                "model": C.EMBED_MODEL,
                "history": [{"idx": j, "course_id": self.cat[j].course_id, "title": self.cat[j].title,
                             "date": d, "recency_weight": float(w)} for j, w, d in zip(hidx, hw, hdates)],
            },
            "retrieval": {
                "note": "Tập ứng viên là toàn bộ khóa chưa học (truy hồi vét cạn, như notebook xếp hạng cả 178 khóa)",
                "by_profile": top(raw["ho_so"][0]) if pv is not None else [],
                "by_history_semantic": top(raw["bge"][0]) if hidx else [],
            },
            "components": comp_stats,
            "ranking": table,
            "filtered": [{**f, "title": self.cat[f["idx"]].title, "course_id": self.cat[f["idx"]].course_id}
                         for f in filtered[:20]],
        }
