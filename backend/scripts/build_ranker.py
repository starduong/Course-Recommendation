"""Học + chọn + đánh giá tầng xếp hạng thứ hai (recsys/hybrid/ranker.py) trên điểm tầng 1 của một lần build_hybrid.

    python -m scripts.build_ranker logs/hybrid_eval_<ts>_scores.npz            # chỉ đánh giá
    python -m scripts.build_ranker logs/hybrid_eval_<ts>_scores.npz --save     # + ghi logs/ranker_<ts>.json

Giao thức (không nhìn test khi chọn). Hai kịch bản đo cho MỌI ứng viên:
  - "đủ CF" (warm): như build_hybrid – mọi khóa có tín hiệu CF;
  - "khóa lạnh" (cold): một nửa số khóa (ngẫu nhiên, cố định seed) mất tín hiệu CF (z = 0, cf_known = 0) – mô phỏng
    3.836 khóa chưa có lượt học của catalog 4.014 khóa; CombSUM ở kịch bản này cũng mất CF của các khóa đó.
  Học kiểu DropoutNet: mỗi mẫu học được nhân đôi, bản sao có CF bị xóa ở một nửa số khóa (ngẫu nhiên).
  Tiêu chí chọn = trung bình nDCG@10 của hai kịch bản trên nửa B.

  - người val (5.000, như build_hybrid) chia đôi theo mã băm userId: nửa A học, nửa B CHỌN cấu hình;
  - mẫu học: khóa đáp án val (nhãn 1) + 30 khóa âm của build_hybrid (nhãn 0) – như hồi quy logistic ghép ô;
  - ứng viên: CombSUM (tầng 1 hiện tại), hồi quy logistic chỉ trên 5 điểm z, trên mọi đặc trưng, mọi đặc trưng trừ
    pop_prior (kiểm tra phụ thuộc vào độ phổ biến crawl), cây tăng cường (tham chiếu, không dùng để phục vụ);
    lưới C ∈ {0,01; 0,1; 1; 10};
  - chọn theo nDCG@10 (xếp hạng MỌI khóa chưa học) trên nửa B → học lại trên toàn bộ val → đo test MỘT lần,
    so cặp với CombSUM (bootstrap 1.000 lần, KTC 95%), theo nhóm độ dài lịch sử.
  - đa dạng hóa MMR trên MMR_POOL khóa đầu của tầng 2: λ ∈ {1; 0,9; …; 0,5} – chọn λ NHỎ NHẤT (đa dạng nhất) mà nDCG@10
    trên nửa B KHÔNG giảm có ý nghĩa so với λ = 1 (KTC 95% của chênh lệch chứa 0 hoặc dương); đo test một lần:
    nDCG@10 và độ tương đồng nội danh sách (ILS@10, cosine e5 tên + kỹ năng + mục tiêu học).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402

from recsys.hybrid import config as C  # noqa: E402
from recsys.hybrid import ranker as RK  # noqa: E402
from recsys.hybrid.core import bootstrap_ci, metrics, nd, rank_of, zt  # noqa: E402

log = logging.getLogger("build_ranker")
COMPS = ("itemknn", "bpr", "ncf", "lexical", "semantic")


def item_side(course_ids: list[str], data_dir: Path) -> RK.ItemSide:
    k = pd.read_csv(data_dir / "khoa_hoc.csv", low_memory=False).set_index("courseId").loc[course_ids]
    return RK.ItemSide(k.ky_nang_dat_duoc.tolist(), k.yeu_cau_dau_vao.tolist(), k.linh_vuc_con.tolist(),
                       k.cap_do.tolist(), k.chuoi.tolist(), k.thu_tu_chuoi.tolist(), k.rating.tolist(),
                       k.so_luot_cham_sao.tolist())


def split_feats(z: np.lib.npyio.NpzFile, split: str, it: RK.ItemSide, rows=None):
    us = z[f"US_{split}"] if rows is None else z[f"US_{split}"][rows]
    sel = slice(None) if rows is None else rows
    pre = "Zv" if split == "val" else "Zt"
    Z = {c: z[f"{pre}_{c}"][sel] for c in COMPS}
    seen = z[f"W_{split}"][us] > 0
    return RK.features(Z, seen, it), seen, z[f"TGT_{split}"][us]


def fit(F, NEG, feats, C_, kind="lr", seed=C.SEED):
    """Học trên khóa đáp án + khóa âm; DropoutNet: thêm bản sao có CF bị xóa ở ~50% khóa."""
    cols = [RK.FEATURES.index(f) for f in feats]
    Fs = F[np.arange(len(NEG))[:, None], NEG]                              # (U, 1 + âm, F)
    g = np.random.default_rng(seed)
    Fc = RK.make_cold(Fs, g.random(Fs.shape[:2]) < 0.5)
    X = np.concatenate([Fs, Fc])[..., cols].reshape(-1, len(cols))
    y = np.zeros((2 * len(NEG), NEG.shape[1]), np.int8)
    y[:, 0] = 1                                     # NEG[:, 0] = khóa đáp án
    y = y.ravel()
    if kind in ("hgb", "hgb_mono"):
        p = C_ or {}
        mono = [RK.MONOTONE[f] for f in feats] if kind == "hgb_mono" else None
        m = HistGradientBoostingClassifier(learning_rate=0.05, max_iter=p.get("max_iter", 200),
                                           max_leaf_nodes=p.get("max_leaf_nodes", 31), min_samples_leaf=p.get("msl", 20),
                                           monotonic_cst=mono, random_state=C.SEED).fit(X, y)
        return ("hgb", RK.TreeRanker(feats, m), cols)
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1
    lr = LogisticRegression(C=C_, max_iter=3000).fit((X - mu) / sd, y)
    return ("lr", RK.LinearRanker(feats, mu, sd, lr.coef_[0], lr.intercept_[0]), cols)


def stage1(F, seen):
    """CombSUM tầng 1 tính lại từ cột đặc trưng (đúng với cả kịch bản khóa lạnh: CF đã bị xóa)."""
    tot = sum(F[..., RK.FEATURES.index(f)] for f in RK.COMPONENT_FEATS)
    return zt(tot, seen)


def score(model, F, seen):
    """Điểm tầng 2, phá hòa điểm bằng thứ tự tầng 1 (như engine.final_score)."""
    return RK.tie_break(model[1].score(F), stage1(F, seen)) if model is not None else stage1(F, seen)


def scenarios(F, seen, seed):
    """→ {"warm": F, "cold": F với CF bị xóa ở ~50% khóa} (mặt nạ cố định theo seed)."""
    return {"warm": F, "cold": RK.make_cold(F, np.random.default_rng(seed).random(F.shape[:2]) < 0.5)}


def load_vectors(course_ids: list[str]) -> np.ndarray:
    """Vector nội dung (ranker.item_vectors) của các khóa, đọc vector e5 chunk của phiên bản đang hoạt động trong DB."""
    from sqlalchemy import select
    from app.db import models as M
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        mv = db.scalar(select(M.RecModelVersion).where(M.RecModelVersion.is_active))
        rows = db.execute(select(M.Course.course_key, M.CourseChunk.chunk_key, M.CourseChunkEmbedding.vector)
                          .join(M.CourseChunk, M.CourseChunk.course_id == M.Course.id)
                          .join(M.CourseChunkEmbedding, M.CourseChunkEmbedding.chunk_id == M.CourseChunk.id)
                          .where(M.CourseChunkEmbedding.model_id == mv.embedding_model_id,
                                 M.CourseChunk.chunk_key.in_(RK.DIVERSITY_CHUNKS))).all()
    pos = {c: i for i, c in enumerate(course_ids)}
    E = {k: np.zeros((len(course_ids), C.SEM_DIM), np.float32) for k in RK.DIVERSITY_CHUNKS}
    HAS = {k: np.zeros(len(course_ids), bool) for k in RK.DIVERSITY_CHUNKS}
    for ck, key, v in rows:
        if ck in pos:
            E[key][pos[ck]] = np.asarray(v, np.float32)
            HAS[key][pos[ck]] = True
    return RK.item_vectors(E, HAS)


def mmr_eval(S, seen, tgt, V, lam):
    """→ (nDCG@10 từng người, ILS@10 từng người) sau MMR trên MMR_POOL khóa đầu."""
    ndc, ils = np.zeros(len(S)), np.zeros(len(S))
    for u in range(len(S)):
        s = np.where(seen[u], -np.inf, S[u])
        cand = [int(i) for i in np.argsort(-s)[:RK.MMR_POOL] if np.isfinite(s[i])]
        top = RK.mmr(cand, s, V, lam, 10)
        if tgt[u] in top:
            ndc[u] = 1 / np.log2(top.index(tgt[u]) + 2)
        ils[u] = RK.intra_list_similarity(top, V)
    return ndc, ils


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("scores")
    ap.add_argument("--data", default=str(ROOT.parents[1] / "data_Final"))
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    z = np.load(a.scores, allow_pickle=True)          # tệp do build_hybrid của dự án ghi (course_ids bản cũ là object)
    it = item_side(z["course_ids"].tolist(), Path(a.data))
    users = z["users"]
    bam = lambda u: int(hashlib.md5(f"{C.SEED}:ranker:{int(u)}".encode()).hexdigest()[:12], 16)  # noqa: E731
    half = np.array([bam(u) % 2 for u in users[z["US_val"]]])
    A, B = np.where(half == 0)[0], np.where(half == 1)[0]
    Fv, seen_v, tgt_v = split_feats(z, "val", it)
    NEG = z["NEG"]
    SB = scenarios(Fv[B], seen_v[B], 1)

    def evalB(model):
        r = {k: float(nd(rank_of(score(model, F, seen_v[B]), seen_v[B], tgt_v[B])).mean()) for k, F in SB.items()}
        r["mean"] = (r["warm"] + r["cold"]) / 2
        return r

    log.info("val %d người (A %d học / B %d chọn), %d khóa, %d đặc trưng", len(tgt_v), len(A), len(B), it.n, len(RK.FEATURES))
    res, cands = {"combsum": evalB(None)}, {}
    log.info("  %-34s B nDCG@10 warm %.4f cold %.4f mean %.4f", "combsum (tầng 1)", *res["combsum"].values())
    grid = [("lr_all", list(RK.FEATURES), "lr", C_) for C_ in (0.01, 0.1, 1.0)]
    grid += [("lr_all_no_pop", [f for f in RK.FEATURES if f != "pop_prior"], "lr", C_) for C_ in (0.01, 0.1, 1.0)]
    for name, feats in (("hgb_mono_all", list(RK.FEATURES)), ("hgb_mono_no_pop", [f for f in RK.FEATURES if f != "pop_prior"])):
        grid += [(name, feats, "hgb_mono", {"max_iter": mi, "max_leaf_nodes": lv}) for mi in (100, 300) for lv in (15, 31)]
    for name, feats, kind, p in grid:
        key = f"{name}@{p}"
        res[key] = evalB(fit(Fv[A], NEG[A], feats, p, kind))
        cands[key] = (feats, kind, p)
        log.info("  %-34s B nDCG@10 warm %.4f cold %.4f mean %.4f", key, *res[key].values())
    best = max(cands, key=lambda k_: res[k_]["mean"])
    log.info("Chọn trên nửa B: %s (mean %.4f; CombSUM %.4f)", best, res[best]["mean"], res["combsum"]["mean"])
    feats, kind, p = cands[best]
    if res[best]["warm"] < res["combsum"]["warm"] or res[best]["cold"] < res["combsum"]["cold"]:
        log.warning("Ứng viên tốt nhất KHÔNG thắng CombSUM ở cả hai kịch bản trên B – không nên xuất bản")
    model = fit(Fv, NEG, feats, p, kind)
    mA = fit(Fv[A], NEG[A], feats, p, kind)
    del Fv
    Ft, seen_t, tgt_t = split_feats(z, "test", it)
    test, nh = {}, seen_t.sum(1)
    groups = {"history_1_2": (nh >= 1) & (nh <= 2), "history_3_4": (nh >= 3) & (nh <= 4), "history_5_plus": nh >= 5}
    for sc, F in scenarios(Ft, seen_t, 2).items():
        rb = rank_of(score(None, F, seen_t), seen_t, tgt_t)
        rr = rank_of(score(model, F, seen_t), seen_t, tgt_t)
        d = nd(rr) - nd(rb)
        lo, hi = bootstrap_ci(d)
        test[sc] = {"combsum": metrics(rb), "ranker": metrics(rr), "delta_ndcg10": round(float(d.mean()), 4),
                    "ci95": [round(lo, 4), round(hi, 4)],
                    "by_group": {g: {"combsum": round(float(nd(rb[m]).mean()), 4), "ranker": round(float(nd(rr[m]).mean()), 4),
                                     "n": int(m.sum())} for g, m in groups.items()}}
        log.info("TEST %-4s (một lần): CombSUM nDCG@10 %.4f HR@10 %.4f | ranker nDCG@10 %.4f HR@10 %.4f | Δ %+.4f "
                 "KTC95%% [%+.4f; %+.4f]", sc, test[sc]["combsum"]["nDCG@10"], test[sc]["combsum"]["HR@10"],
                 test[sc]["ranker"]["nDCG@10"], test[sc]["ranker"]["HR@10"], d.mean(), lo, hi)
        for g, v in test[sc]["by_group"].items():
            log.info("    %-15s n=%5d CombSUM %.4f ranker %.4f", g, v["n"], v["combsum"], v["ranker"])
    out = {"selected": best, "selection_B": res, "features": feats, "params": p,
           "test": test["warm"], "test_cold": test["cold"],
           "model": {**model[1].to_dict(), "item_stats": it.stats}, "scores_file": Path(a.scores).name}
    if kind == "lr":
        for f, c in sorted(zip(model[1].features, model[1].coef), key=lambda x: -abs(x[1])):
            log.info("  hệ số %-15s %+.3f", f, c)

    # ---- đa dạng hóa MMR: chọn λ trên nửa B (kịch bản đủ CF) bằng mô hình học trên A
    V = load_vectors(z["course_ids"].tolist())
    SBw = score(mA, SB["warm"], seen_v[B])
    base_n, base_i = mmr_eval(SBw, seen_v[B], tgt_v[B], V, 1.0)
    lam_sel, sel = 1.0, {}
    for lam in (0.9, 0.8, 0.7, 0.6, 0.5):
        n_, i_ = mmr_eval(SBw, seen_v[B], tgt_v[B], V, lam)
        lo_, hi_ = bootstrap_ci(n_ - base_n)
        sel[lam] = {"ndcg10": round(float(n_.mean()), 4), "ils10": round(float(i_.mean()), 4),
                    "delta_ci95": [round(lo_, 4), round(hi_, 4)]}
        log.info("  MMR λ=%.1f: B nDCG@10 %.4f (λ=1: %.4f, Δ KTC95%% [%+.4f; %+.4f]) ILS@10 %.3f (λ=1: %.3f)",
                 lam, n_.mean(), base_n.mean(), lo_, hi_, i_.mean(), base_i.mean())
        if hi_ < 0:                     # giảm có ý nghĩa thống kê → dừng, giữ λ trước đó
            break
        lam_sel = lam
    St = score(model, Ft, seen_t)
    t1n, t1i = mmr_eval(St, seen_t, tgt_t, V, 1.0)
    tln, tli = mmr_eval(St, seen_t, tgt_t, V, lam_sel)
    lo_, hi_ = bootstrap_ci(tln - t1n)
    out["mmr"] = {"selected_lambda": lam_sel, "pool": RK.MMR_POOL, "selection_B": sel,
                  "selection_B_lambda1": {"ndcg10": round(float(base_n.mean()), 4), "ils10": round(float(base_i.mean()), 4)},
                  "test": {"lambda1": {"ndcg10": round(float(t1n.mean()), 4), "ils10": round(float(t1i.mean()), 4)},
                           "selected": {"ndcg10": round(float(tln.mean()), 4), "ils10": round(float(tli.mean()), 4)},
                           "delta_ci95": [round(lo_, 4), round(hi_, 4)]}}
    log.info("MMR chọn λ=%.1f | TEST nDCG@10 %.4f → %.4f (KTC95%% [%+.4f; %+.4f]) ILS@10 %.3f → %.3f", lam_sel,
             t1n.mean(), tln.mean(), lo_, hi_, t1i.mean(), tli.mean())
    out["seconds"] = round(time.time() - t0)
    if a.save:
        p_ = ROOT / "logs" / ("ranker_" + Path(a.scores).stem.replace("hybrid_eval_", "").replace("_scores", "") + ".json")
        p_.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
        if isinstance(model[1], RK.TreeRanker):
            import joblib
            joblib.dump(model[1].model, p_.with_suffix(".joblib"))
        log.info("Ghi %s", p_)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
