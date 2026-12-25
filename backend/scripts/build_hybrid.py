"""Huấn luyện + đánh giá mô hình lai **công thức λ · Markov + BGE-M3 + BM25** (BaoCao54_Final_can_bang.ipynb, mục 3b).

    python -m scripts.build_hybrid                       # dữ liệu mặc định: D:\\DATN\\data_Final_can_bang

Kết quả: logs/hybrid_eval_<ts>.json (báo cáo), .pkl (trạng thái để xuất bản), _xgb_lexical.json / _xgb_semantic.json.
Xuất bản lên catalog đang phục vụ: python -m scripts.extend_hybrid_catalog --from-build logs/hybrid_eval_<ts>.pkl

Quy trình (chép notebook, áp cho dữ liệu của notebook – 20.544 người, 278 khóa, 97.719 lượt):
 1. Chia: khóa cuối = test, kế cuối = val; lịch sử val = train, lịch sử test = train + val. Người dùng để HỌC (hồi quy /
    XGBoost) uv = 5.000 người ngẫu nhiên (seed 0); người dùng để CHỌN (mô hình, μ, β) uw = 5.000 người KHÁC (seed 1);
    test = mọi người. Trọng số gần đây w = 0,5^k.
 2. BM25 (ô 6): CountVectorizer(TOK_CH) trên chunk khóa + văn bản hồ sơ; (k1, b) chọn trên uv theo tổng 36 ô; mỗi ô
    chọn gộp tổng / max trên uv. Ô hồ sơ: chunk hồ sơ × 6 chunk khóa (trung_tinh).
 3. BGE-M3 (ô 7): vector dense chuẩn hóa của 6 chunk khóa + chunk hồ sơ; cùng quy trình 36 ô + 18 ô hồ sơ.
 4. Bước 7 (ô 17): XGBoost LambdaMART ghép 54 ô của mỗi họ, học trên uv → điểm → ztk.
 5. Markov (ô 21 / 25): chỉ lượt chuyển trước quý của khóa cần đoán; n_u = Σ w_j · số lượt chuyển đi từ khóa j.
 6. Công thức λ (ô 25): λ_u = λmax·n_u/(n_u+μ); μ ∈ {1 … 1000}, β ∈ {0; 0,1; …; 1}, λmax ∈ {0,2; …; 1} chọn trên uw, lấy
    TRUNG BÌNH nDCG@10 qua 6 mức dữ liệu Markov (giữ 0 / 0,1 / 1 / 5 / 25 / 100% số người khi đếm lượt chuyển). Notebook
    gốc: μ ≤ 50, không trần (λmax = 1) – val còn tăng ở biên μ = 50 và λ ≥ 0,9 với đa số người, nên mở rộng lưới
    (20/12/2026). Mốc so sánh: trọng số cố định và công thức không trần (hybrid_nocap).
 7. Mốc: Phổ biến (theo quý). NCF (chế độ CF) huấn luyện riêng trên Kaggle (data_cf_4114) – scripts/publish_cf_kaggle.py.
"""
from __future__ import annotations

import argparse
import json
import logging
import pickle
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import torch  # noqa: E402
from sklearn.feature_extraction.text import CountVectorizer  # noqa: E402

from recsys.hybrid import config as C  # noqa: E402
from recsys.hybrid import content as CT  # noqa: E402
from recsys.hybrid.core import (agg, binq, bm25_D, bootstrap_ci, course_chunks, dense, fill, formula, lam, metrics,  # noqa: E402
                                nd, rank_of, trung_tinh, zt, ztk)

log = logging.getLogger("build_hybrid")
DEFAULT_DATA = ROOT.parents[1] / "data_Final_can_bang"
MUC = (0, .001, .01, .05, .25, 1.0)        # tỉ lệ người giữ lại khi đếm Markov (ô 25)
MU_GRID = (1, 2, 5, 10, 20, 50, 100, 150, 200, 300, 500, 1000)   # notebook: tới 50 – val còn tăng ở biên nên mở rộng (20/12/2026)
LMAX_GRID = tuple(np.round(np.arange(.2, 1.01, .1), 1).tolist())   # trần λ; 1,0 = công thức gốc (không trần)
BETA_GRID = tuple(np.round(np.arange(0, 1.01, .1), 1).tolist())
FIXED_A = tuple(np.round(np.arange(.1, .91, .1), 1).tolist())
# --notebook-grid: đúng lưới ô 25 (mục 3b) của notebook – MU = (1, 2, 5, 10, 20, 50), β 0..1 bước 0,1, KHÔNG trần
# (λ = n/(n+μ)). Chỉ để tái lập số của notebook: val còn tăng ở biên μ = 50 nên μ = 50 chưa phải điểm tốt nhất.
# --no-cap: dạng công thức của notebook (λmax = 1, không trần), cùng giao thức chọn (TB 6 mức, người uw) nhưng lưới μ
# rộng (MU_GRID) để điểm chọn nằm TRONG lưới (25/12/2026: μ = 150, β = 0,5).
# --lambda-max X: trần λmax cố định = X (người dùng chọn 0,55 cho bản 278 khóa, 25/12/2026), μ, β chọn trên val như trên.
NOTEBOOK_MU_GRID = (1, 2, 5, 10, 20, 50)
NOTEBOOK_LMAX_GRID = (1.0,)
CHUNK_USERS = 1500


def say(msg: str) -> None:
    log.info(msg)


def dataset_profiles() -> dict[int, dict[str, str]]:
    """userId → chunk hồ sơ, dựng từ learner_profiles bằng đúng hàm phục vụ (hybrid_service._chunks_of).
    Như notebook ('mô tả thay tên'): ngành = định nghĩa CIP 2020 của mã ngành, nghề = mô tả nghề O*NET của mã nghề.
    KHÁC notebook: giá trị chưa có mã (notebook dùng chữ gốc) không thành chunk – xem docs/TAXONOMY.md."""
    from app.db.session import SessionLocal
    from app.services.hybrid_service import dataset_profile_chunks
    with SessionLocal() as db:
        return dataset_profile_chunks(db)


class Experiment:
    def __init__(self, data_dir: Path, profiles: dict[int, dict[str, str]]):
        rd = lambda f: pd.read_csv(data_dir / f, dtype={"courseId": str}, low_memory=False)  # noqa: E731
        k, tr, va, te = rd("khoa_hoc.csv"), rd("train.csv"), rd("val.csv"), rd("test.csv")
        tr["ord"] = np.arange(len(tr)); va["ord"] = 10 ** 8; te["ord"] = 2 * 10 ** 8
        cid = pd.Series(np.arange(len(k)), index=k.courseId)
        users = np.sort(te.userId.unique())
        uid = pd.Series(np.arange(len(users)), index=users)
        for d in (tr, va, te):
            d["u"], d["i"] = d.userId.map(uid).values, d.courseId.map(cid).values
        self.k, self.tr, self.va, self.te, self.users = k, tr, va, te, users
        self.NI, self.NU = len(k), len(users)
        self.HIST = {"val": tr, "test": pd.concat([tr, va])}
        self.TGT = {s: d.set_index("u").i.reindex(np.arange(self.NU)).values.astype(int) for s, d in (("val", va), ("test", te))}
        NU = self.NU
        self.uv = np.sort(np.random.default_rng(C.SEED).choice(NU, min(C.VAL_USERS, NU), replace=False))
        self.ut = np.arange(NU)
        self.uw = np.sort(np.random.default_rng(C.SEED + 1).choice(np.setdiff1d(self.ut, self.uv),
                                                                   min(C.VAL_USERS, NU - len(self.uv)), replace=False))
        self.W, self.SEEN = {}, {}
        for s, h in self.HIST.items():
            h = h.sort_values(["u", "ngay", "ord"], kind="stable")
            p = h.groupby("u").cumcount(ascending=False).values
            self.W[s] = np.zeros((NU, self.NI), np.float32)
            self.W[s][h.u.values, h.i.values] = 0.5 ** p
            self.SEEN[s] = self.W[s] > 0
        chunks = [course_chunks(r.ten, r.ky_nang_dat_duoc, r.muc_tieu_hoc_tap, r.yeu_cau_dau_vao, r.mo_ta, r.noi_dung)
                  for r in k.itertuples()]
        self.KEYS = list(C.COURSE_KEYS)
        self.CH = {key: [c[key] for c in chunks] for key in self.KEYS}
        self.HAS = {f: np.array([bool(x) for x in v]) for f, v in self.CH.items()}
        self.PAIRS = [(a, b) for a in self.KEYS for b in self.KEYS]
        PCH = {h: [profiles.get(int(u), {}).get(h, "") for u in users] for h in C.PROFILE_KEYS}
        self.PCH = {h: v for h, v in PCH.items() if any(v)}
        self.PKEYS = list(self.PCH)
        self.UNIQ = sorted({t for v in self.PCH.values() for t in v if t})
        pidx = {t: j for j, t in enumerate(self.UNIQ)}
        self.PIX = {h: np.array([pidx.get(t, len(self.UNIQ)) for t in v]) for h, v in self.PCH.items()}
        self.R: dict[str, dict] = {}
        self.fam: dict[str, dict] = {}
        say(f"{NU:,} người | {self.NI} khóa | {len(tr) + len(va) + len(te):,} lượt | uv {len(self.uv):,} | "
            f"uw {len(self.uw):,} | test {NU:,} | hồ sơ: {self.PKEYS} ({len(self.UNIQ):,} văn bản)")

    # ------------------------------------------------------------------ tiện ích
    def rank(self, S, s, us):
        return rank_of(S, self.SEEN[s][us], self.TGT[s][us])

    def ndcg(self, S, s, us):
        return float(nd(self.rank(S, s, us)).mean())

    def record(self, key, Sv, St, label):
        """Sv: điểm người uw (val), St: điểm mọi người (test)."""
        rt = self.rank(St, "test", self.ut)
        self.R[key] = {"val": self.ndcg(Sv, "val", self.uw), "rt": rt, "test": metrics(rt), "label": label}
        say(f"  {key:<10} val(uw) nDCG@10 {self.R[key]['val']:.4f} | test {self.R[key]['test']['nDCG@10']:.4f}")

    def chon_kieu(self, G):
        uv = self.uv
        v = {g: self.ndcg(agg(G, self.W["val"][uv], g), "val", uv) for g in ("tong", "max")}
        return max(v, key=v.get)

    # ------------------------------------------------------------------ 54 ô
    def cells(self, fam: str, s: str, us: np.ndarray) -> np.ndarray:
        """người × khóa × 54 ô (z, kẹp ±10) theo thứ tự của self.fam[fam]['features']."""
        F = self.fam[fam]
        seen = self.SEEN[s][us]
        out = np.empty((len(us), self.NI, len(F["features"])), np.float32)
        for j, f in enumerate(F["features"]):
            if f["side"] == "course":
                S = agg(F["G"][(f["q"], f["d"])], self.W[s][us], f["agg"])
            else:
                S = F["PS"][f["d"]][self.PIX[f["q"]][us]]
            out[:, :, j] = zt(S, seen)
        return out

    def _family(self, fam: str, Gs: dict, PS: dict):
        t0 = time.time()
        feats = []
        for a, b in self.PAIRS:
            feats.append({"side": "course", "q": a, "d": b, "agg": self.chon_kieu(Gs[(a, b)])})
        for h in self.PKEYS:
            for b in self.KEYS:
                feats.append({"side": "profile", "q": h, "d": b, "agg": None})
        self.fam[fam] = {"G": Gs, "PS": PS, "features": feats}
        Zv = self.cells(fam, "val", self.uv).astype(np.float16)          # như notebook (float16)
        bst, best_it = CT.train(Zv, ~self.SEEN["val"][self.uv], self.TGT["val"][self.uv], C.SEED, log)
        del Zv
        self.fam[fam].update(bst=bst, best_iteration=best_it)
        import xgboost as xgb

        def score(s, us):
            out = []
            for a in range(0, len(us), CHUNK_USERS):
                X = self.cells(fam, s, us[a:a + CHUNK_USERS])
                p = bst.predict(xgb.DMatrix(X.reshape(-1, X.shape[2])), iteration_range=(0, best_it + 1))
                out.append(p.reshape(X.shape[0], self.NI))
            return np.vstack(out)
        Sv = ztk(score("val", self.uw), self.SEEN["val"][self.uw])
        St = ztk(score("test", self.ut), self.SEEN["test"][self.ut])
        self.fam[fam].update(Zv=Sv, Zt=St)
        self.record(fam, Sv, St, f"{C.MODES[fam]['label']}")
        say(f"  {fam}: {len(feats)} ô, XGBoost {best_it + 1} vòng ({time.time() - t0:.0f}s)")

    # ------------------------------------------------------------------ BM25
    def run_lexical(self):
        t0 = time.time()
        CV = CountVectorizer(dtype=np.float32, **C.TOK_CH).fit([t for f in self.KEYS for t in self.CH[f] if t] + self.UNIQ)
        Cc = {f: CV.transform(self.CH[f]).tocsr() for f in self.KEYS}
        PQ = binq(CV.transform(self.UNIQ + [""]).tocsr())
        best = None
        for k1, b in C.BM25_GRID:
            Gs = {(a, c): fill(dense(binq(Cc[a]) @ bm25_D(Cc[c], k1, b).T), self.HAS[a], self.HAS[c]) for a, c in self.PAIRS}
            tot = sum(zt(agg(G, self.W["val"][self.uv], self.chon_kieu(G)), self.SEEN["val"][self.uv]) for G in Gs.values())
            v = self.ndcg(tot, "val", self.uv)
            say(f"    BM25 k1={k1} b={b}: val(uv) nDCG@10 tổng 36 ô {v:.4f}")
            if best is None or v > best[0]:
                best = (v, (k1, b), Gs)
        _, (K1, B1), Gs = best
        D = {c: bm25_D(Cc[c], K1, B1) for c in self.KEYS}
        PS = {c: trung_tinh(dense(PQ @ D[c].T), self.HAS[c]) for c in self.KEYS}
        self.lex = {"CV": CV, "k1": K1, "b": B1}
        say(f"  BM25 từng trường: k1 = {K1}, b = {B1} | {len(CV.vocabulary_):,} thuật ngữ ({time.time() - t0:.0f}s)")
        self._family("lexical", Gs, PS)

    # ------------------------------------------------------------------ BGE-M3
    def run_semantic(self):
        from recsys.hybrid.encoder import semantic_encoder
        t0 = time.time()
        E = {f: semantic_encoder.encode(self.CH[f]) for f in self.KEYS}
        PU = semantic_encoder.encode(self.UNIQ + [""])
        semantic_encoder.save_cache()
        say(f"  {C.SEM_MODEL}: {sum(int(h.sum()) for h in self.HAS.values())} chunk khóa + {len(self.UNIQ)} văn bản hồ sơ "
            f"({time.time() - t0:.0f}s)")
        Gs = {(a, c): fill(E[a] @ E[c].T, self.HAS[a], self.HAS[c]) for a, c in self.PAIRS}
        PS = {c: trung_tinh(PU @ E[c].T, self.HAS[c]) for c in self.KEYS}
        self._family("semantic", Gs, PS)

    # ------------------------------------------------------------------ Markov + phổ biến (theo quý)
    def run_markov(self):
        t0 = time.time()
        ALL = pd.concat([self.tr, self.va, self.te])[["u", "i", "ngay", "ord"]].sort_values(["u", "ngay", "ord"]).reset_index(drop=True)
        ALL["d"] = pd.to_datetime(ALL.ngay)
        nx = ALL.groupby("u").i.shift(-1); m_ = nx.notna()
        PSQ = pd.DataFrame({"a": ALL.i[m_].values, "b": nx[m_].astype(int).values, "d": ALL.groupby("u").d.shift(-1)[m_].values})
        PSU = ALL.u[m_].values
        TD = {s: pd.to_datetime(d.set_index("u").ngay).reindex(np.arange(self.NU)) for s, d in (("val", self.va), ("test", self.te))}
        self.BK = {s: TD[s].dt.to_period("Q").dt.start_time.values for s in TD}
        self.ALL, self.TD = ALL, TD
        hh = np.random.default_rng(7).random(self.NU)
        NI = self.NI

        def level(f):
            q0 = PSQ[hh[PSU] < f]
            o = []
            for s, us in (("val", self.uw), ("test", self.ut)):
                Cm, n, bk = np.zeros((len(us), NI), np.float32), np.zeros(len(us), np.float32), self.BK[s][us]
                for st in np.unique(bk):
                    j = np.where(bk == st)[0]
                    q = q0[q0.d < st]
                    M = np.zeros((NI, NI), np.float32)
                    np.add.at(M, (q.a.values, q.b.values), 1)
                    t = M.sum(1)
                    Cm[j] = self.W[s][us[j]] @ (M / t.clip(1)[:, None])
                    n[j] = self.W[s][us[j]] @ t
                o.append((ztk(Cm, self.SEEN[s][us]), n[:, None]))
            return o
        self.MK = [level(f) for f in MUC]
        (mv, nv), (mt, nt) = self.MK[-1]
        self.record("markov", mv, mt, "Markov bậc 1")
        # phổ biến (theo quý) – mốc
        pops = {}
        for s, us in (("val", self.uw), ("test", self.ut)):
            out, bk = np.zeros((len(us), NI), np.float32), self.BK[s][us]
            for st in np.unique(bk):
                j = np.where(bk == st)[0]
                out[j] = np.log1p(np.bincount(ALL.i[ALL.d < st].values, minlength=NI))[None]
            pops[s] = ztk(out, self.SEEN[s][us])
        self.record("pop", pops["val"], pops["test"], "MostPop")
        say(f"  Markov + phổ biến theo quý: {len(np.unique(self.BK['test']))} quý ({time.time() - t0:.0f}s)")

    # ------------------------------------------------------------------ công thức λ (mục 3b)
    def run_formula(self):
        Nv, Nt = self.fam["semantic"]["Zv"], self.fam["semantic"]["Zt"]
        Bv, Bt = self.fam["lexical"]["Zv"], self.fam["lexical"]["Zt"]

        def cd(x, N, B, a, be):
            return a * (be * N + (1 - be) * B) + (1 - a) * x[0]

        def ct(x, N, B, mu, be, lm=1.0):
            return formula(x[0], x[1], N, B, mu, be, lm)

        vtb = lambda f, p: float(np.mean([self.ndcg(f(x[0], Nv, Bv, *p), "val", self.uw) for x in self.MK]))  # noqa: E731
        grid = {(mu, be, lm): vtb(ct, (mu, be, lm)) for mu in MU_GRID for be in BETA_GRID for lm in LMAX_GRID}
        pl = max((p for p in grid if p[2] in LMAX_GRID), key=grid.get)
        if not any(p[2] == 1.0 for p in grid):                          # trần cố định: vẫn dò dạng không trần để so cặp
            grid.update({(mu, be, 1.0): vtb(ct, (mu, be, 1.0)) for mu in MU_GRID for be in BETA_GRID})
        pn = max((p for p in grid if p[2] == 1.0), key=grid.get)          # tốt nhất khi KHÔNG trần (dạng gốc) – để so cặp
        gridc = {(a, be): vtb(cd, (a, be)) for a in FIXED_A for be in BETA_GRID}
        pc = max(gridc, key=gridc.get)
        self.mu, self.beta, self.lmax = float(pl[0]), float(pl[1]), float(pl[2])
        self.fixed = {"content": float(pc[0]), "beta": float(pc[1])}
        self.nocap = {"mu": float(pn[0]), "beta": float(pn[1])}
        say(f"  công thức: μ = {pl[0]}, β (ngữ nghĩa = BGE-M3) = {pl[1]}, λmax = {pl[2]} | không trần: μ = {pn[0]}, "
            f"β = {pn[1]} | cố định: nội dung {pc[0]}, β = {pc[1]}")
        full = self.MK[-1]
        self.record("hybrid", ct(full[0], Nv, Bv, *pl), ct(full[1], Nt, Bt, *pl), C.MODES["hybrid"]["label"])
        self.record("hybrid_nocap", ct(full[0], Nv, Bv, *pn), ct(full[1], Nt, Bt, *pn), "Công thức λ không trần (λmax = 1)")
        self.record("fixed", cd(full[0], Nv, Bv, *pc), cd(full[1], Nt, Bt, *pc), "Trọng số cố định")
        levels = []
        for f, x in zip(MUC, self.MK):
            R_ = {t: nd(self.rank(S, "test", self.ut)) for t, S in (
                ("semantic", Nt), ("lexical", Bt), ("markov", x[1][0]), ("fixed", cd(x[1], Nt, Bt, *pc)),
                ("hybrid_nocap", ct(x[1], Nt, Bt, *pn)), ("hybrid", ct(x[1], Nt, Bt, *pl)))}
            row = {"share": f, "n_median": float(np.median(x[1][1])), **{t: round(float(v.mean()), 4) for t, v in R_.items()}}
            for b in ("markov", "fixed", "hybrid_nocap"):
                d = R_["hybrid"] - R_[b]
                lo, hi = bootstrap_ci(d)
                row[f"hybrid_vs_{b}"] = {"diff": round(float(d.mean()), 4), "ci95": [round(lo, 4), round(hi, 4)]}
            levels.append(row)
        self.levels = levels
        self.grid = {f"{mu}|{be}|{lm}": round(v, 4) for (mu, be, lm), v in grid.items()}
        lt = lam(full[1][1][:, 0], *pl[::2])
        self.lambda_test = {q: round(float(np.percentile(lt, p)), 4) for q, p in (("p10", 10), ("median", 50), ("p90", 90))}
        n_ = full[1][1][:, 0]
        self.n_groups = {"n<5": n_ < 5, "5-19": (n_ >= 5) & (n_ < 20), "20-99": (n_ >= 20) & (n_ < 100),
                         "100-299": (n_ >= 100) & (n_ < 300), "300+": n_ >= 300}

    # ------------------------------------------------------------------ báo cáo
    def report(self) -> dict:
        nh = self.SEEN["test"].sum(1)
        prof = np.array([any(self.PCH[h][u] for h in self.PKEYS) for u in range(self.NU)])
        spo = pd.read_csv(self.data_dir / "spec_order.csv").groupby("courseId").spec_id.agg(set).to_dict()
        e_ = set()
        Hl = self.HIST["test"].groupby("u").courseId.agg(list)
        tiep = np.array([bool(spo.get(c, e_) & e_.union(*[spo.get(x, e_) for x in Hl.get(u, [])]))
                         for u, c in zip(range(self.NU), self.k.courseId.values[self.TGT["test"]])])
        groups = {"all": np.ones(self.NU, bool), "next_in_series": tiep, "not_in_series": ~tiep,
                  "history_2": nh == 2, "history_3_4": (nh >= 3) & (nh <= 4), "history_5_plus": nh >= 5,
                  "has_profile": prof, "no_profile": ~prof, "udemy": self.users >= 10 ** 10,
                  **{f"markov_n_{g}": m for g, m in getattr(self, "n_groups", {}).items()}}
        out = {"protocol": "BaoCao54_Final_can_bang.ipynb – khóa cuối = test, kế cuối = val; xếp hạng mọi khóa chưa học; "
                           "XGBoost học trên 5.000 người val (uv), μ/β/λmax chọn trên 5.000 người val KHÁC (uw) theo TB 6 mức dữ liệu Markov, test = mọi người",
               "methods": {}, "groups": {g: int(m.sum()) for g, m in groups.items()}, "paired": [],
               "formula": {"mu": self.mu, "beta": self.beta, "lambda_max": self.lmax, "nocap": self.nocap, "fixed": self.fixed,
                           "levels": self.levels, "grid": self.grid, "lambda_test": self.lambda_test,
                           "mu_grid": list(MU_GRID), "beta_grid": list(BETA_GRID), "lmax_grid": list(LMAX_GRID),
                           "levels_share": list(MUC)},
               "content": {fam: {"best_iteration": self.fam[fam]["best_iteration"], "n_features": len(self.fam[fam]["features"])}
                           for fam in self.fam},
               "bm25": {"k1": self.lex["k1"], "b": self.lex["b"]}}
        for key, r in self.R.items():
            out["methods"][key] = {"label": r["label"], "val_ndcg10": round(r["val"], 4),
                                   **{f"test_{k}": round(v, 4) for k, v in r["test"].items()},
                                   "by_group": {g: round(float(nd(r["rt"][m]).mean()), 4) for g, m in groups.items() if m.any()}}
        for a, b in (("hybrid", "markov"), ("hybrid", "fixed"), ("hybrid", "hybrid_nocap"), ("hybrid", "semantic"),
                     ("hybrid", "lexical"),
                     ("semantic", "lexical")):
            if a in self.R and b in self.R:
                d = nd(self.R[a]["rt"]) - nd(self.R[b]["rt"])
                lo, hi = bootstrap_ci(d)
                out["paired"].append({"a": a, "b": b, "diff": round(float(d.mean()), 4), "ci95": [round(lo, 4), round(hi, 4)],
                                      "significant": lo > 0 or hi < 0})
        return out


STATE_KEYS = ("PKEYS", "lex", "mu", "beta", "lmax", "fixed", "NI")


def save_state(X: Experiment, path: Path) -> None:
    st = {k: getattr(X, k, None) for k in STATE_KEYS}
    st["course_ids"] = X.k.courseId.astype(str).tolist()
    st["data_dir"] = str(X.data_dir)
    st["content"] = {}
    for fam, F in X.fam.items():
        mp = path.with_name(path.stem + f"_xgb_{fam}.json")
        F["bst"].save_model(str(mp))
        st["content"][fam] = {"features": F["features"], "best_iteration": F["best_iteration"], "model_file": mp.name}
    with open(path, "wb") as f:
        pickle.dump(st, f)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(DEFAULT_DATA))
    ap.add_argument("--notebook-grid", action="store_true",
                    help="tái lập đúng lưới mục 3b của notebook (μ ≤ 50, không trần λmax)")
    ap.add_argument("--no-cap", action="store_true",
                    help="dạng công thức của notebook (λmax = 1), lưới μ rộng 1–1000")
    ap.add_argument("--lambda-max", type=float, default=None,
                    help="cố định trần λmax (vd 0.55 – bản 278 khóa từ 25/12/2026); μ, β vẫn chọn trên val như ô 25")
    a = ap.parse_args()
    global MU_GRID, LMAX_GRID
    if a.lambda_max is not None:
        if not 0 < a.lambda_max <= 1:
            ap.error("--lambda-max phải trong (0, 1]")
        LMAX_GRID = (round(float(a.lambda_max), 4),)
        say(f"Trần cố định λmax = {LMAX_GRID[0]}; lưới μ ∈ {MU_GRID}, β ∈ {BETA_GRID}")
    if a.notebook_grid and a.lambda_max is None:
        MU_GRID, LMAX_GRID = NOTEBOOK_MU_GRID, NOTEBOOK_LMAX_GRID
        say(f"Lưới notebook mục 3b: μ ∈ {MU_GRID}, β ∈ {BETA_GRID}, λmax = 1 (không trần)")
    elif a.no_cap and a.lambda_max is None:
        LMAX_GRID = NOTEBOOK_LMAX_GRID
        say(f"Không trần (dạng notebook), lưới rộng: μ ∈ {MU_GRID}, β ∈ {BETA_GRID}, λmax = 1")
    torch.set_num_threads(max(1, torch.get_num_threads()))
    t0 = time.time()
    data_dir = Path(a.data).resolve()
    X = Experiment(data_dir, dataset_profiles())
    X.data_dir = data_dir
    say("== Markov, phổ biến (theo quý)"); X.run_markov()
    say("== BM25 chunk – 54 ô – XGBoost"); X.run_lexical()
    say("== BGE-M3 chunk – 54 ô – XGBoost"); X.run_semantic()
    say("== Công thức λ (mục 3b)"); X.run_formula()
    rep = X.report()
    rep["minutes"] = round((time.time() - t0) / 60, 1)
    out = ROOT / "logs" / f"hybrid_eval_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    save_state(X, out.with_suffix(".pkl"))
    say(f"Báo cáo: {out}")
    for k, v in rep["methods"].items():
        say(f"  {k:<10} val {v['val_ndcg10']:.4f} | test nDCG@10 {v['test_nDCG@10']:.4f} HR@10 {v['test_HR@10']:.4f} "
            f"MRR {v['test_MRR']:.4f}")
    say("Xuất bản: python -m scripts.extend_hybrid_catalog --from-build " + str(out.with_suffix(".pkl")))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
