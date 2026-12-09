"""Huấn luyện + đánh giá + xuất bản mô hình **Lai CombSUM · CF + từ vựng + ngữ nghĩa** cho ứng dụng.

    python -m scripts.build_hybrid                # đầy đủ (≈ 15–30 phút CPU)
    python -m scripts.build_hybrid --no-publish   # chỉ đánh giá, không ghi DB / artifacts

Quy trình chép từ DaiDien_MoHinh.ipynb (hàm chay_tap), áp cho dữ liệu của ứng dụng (data_Final, Coursera):
 1. Chia: lịch sử val = train, lịch sử test = train + val; đáp án = khóa val / test của từng người.
    Người val = 5.000 người chọn theo mã băm userId (VAL_USERS); người test = mọi người.
 2. CF: ItemKNN, Phổ biến tính "sạch theo quý" (chỉ dữ liệu trước quý của đáp án). Markov bậc 1 của notebook
    đã BỎ theo yêu cầu (07/12/2026).
    BPR-MF, NCF: chọn (f, wd, số epoch) trên val như notebook (người có đáp án val sau 2023-01-01).
    KHÁC notebook: không huấn luyện lại BPR/NCF cho từng quý (CPU) – huấn luyện một lần trên lịch sử của tập.
 3. Từ vựng: CountVectorizer(TOK_CH) trên mọi chunk + văn bản hồ sơ; BM25 chunk, (k1, b) chọn trên val
    (tổng 36 ô); mỗi ô chọn gộp tổng / max trên val; ô hồ sơ: chunk hồ sơ × 6 chunk khóa.
    Hồi quy logistic (khóa đáp án + 30 khóa âm / người val) ghép 36 ô + ô hồ sơ.
 4. Ngữ nghĩa: e5-base-v2 cho 6 chunk khóa + chunk hồ sơ; cùng quy trình 36 ô + hồ sơ + hồi quy logistic.
 5. Lai CombSUM: cộng điểm z của ItemKNN, BPR-MF, NCF, từ vựng, ngữ nghĩa (bằng nhau) → chuẩn hóa z.
 6. Xuất bản: BPR/NCF huấn luyện lại trên TOÀN BỘ lượt học với cấu hình đã chọn; ghi chunk, vector e5, trọng số
    BM25 (sparsevec), hệ số hồi quy vào PostgreSQL; mô hình CF vào artifacts/hybrid/<version>/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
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
from sklearn.linear_model import LogisticRegression  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from recsys.hybrid import cf as CF  # noqa: E402
from recsys.hybrid import config as C  # noqa: E402
from recsys.hybrid.core import (agg, binq, bm25_D, bootstrap_ci, course_chunks, dense, fill, metrics, nd,  # noqa: E402
                                rank_of, zt)
from recsys.hybrid.encoder import semantic_encoder  # noqa: E402

log = logging.getLogger("build_hybrid")
NCF_CUT = "2023-01-01"


def say(msg: str) -> None:
    log.info(msg)


# ====================================================================== dữ liệu
def load_data(data_dir: Path, profiles: dict[int, dict[str, str]]):
    k = pd.read_csv(data_dir / "khoa_hoc.csv", low_memory=False)
    tr, va, te = (pd.read_csv(data_dir / f"{s}.csv") for s in ("train", "val", "test"))
    HS = pd.read_csv(data_dir / "nguoi_hoc.csv")
    tr["ord"] = np.arange(len(tr)); va["ord"] = 10 ** 8; te["ord"] = 2 * 10 ** 8
    cid = pd.Series(np.arange(len(k)), index=k.courseId)
    users = np.sort(np.union1d(va.userId.unique(), te.userId.unique()))
    uid = pd.Series(np.arange(len(users)), index=users)
    for d in (tr, va, te):
        d["u"], d["i"] = d.userId.map(uid).values, d.courseId.map(cid).values
    tr = tr[tr.u.notna() & tr.i.notna()].copy()
    for d in (tr, va, te):
        d["u"], d["i"] = d.u.astype(int), d.i.astype(int)
    HS = HS.set_index("userId").reindex(users)
    chunks = [course_chunks(r.ten, r.ky_nang_dat_duoc, r.muc_tieu_hoc_tap, r.yeu_cau_dau_vao, r.mo_ta, r.noi_dung)
              for r in k.itertuples()]
    CH = {key: [c[key] for c in chunks] for key in C.COURSE_KEYS}
    # chunk hồ sơ: CÙNG hàm với lúc phục vụ (hybrid_service._chunks_of) – nghề = mô tả O*NET của mã nghề trong DB
    PCH = {h: [profiles.get(int(u), {}).get(h, "") for u in users] for h in C.PROFILE_KEYS}
    PCH = {h: v for h, v in PCH.items() if any(v)}
    return k, tr, va, te, users, HS, CH, PCH


def dataset_profiles() -> dict[int, dict[str, str]]:
    """userId của dữ liệu → chunk hồ sơ, dựng từ learner_profiles (mã ISCED / O*NET đã gán) bằng đúng hàm phục vụ.
    KHÁC notebook (08/12/2026): chunk nghề = mô tả nghề O*NET (MO_TA_NGHE) thay cho tên nghề; không còn chunk riêng
    "career_desc"; giá trị chưa có mã trong danh mục không thành chunk."""
    from app.db.session import SessionLocal
    from app.services.hybrid_service import dataset_profile_chunks
    with SessionLocal() as db:
        return dataset_profile_chunks(db)


# ====================================================================== thí nghiệm
class Experiment:
    def __init__(self, k, tr, va, te, users, HS, CH, PCH):
        self.k, self.tr, self.va, self.te, self.users, self.HS, self.CH, self.PCH = k, tr, va, te, users, HS, CH, PCH
        self.NI, self.NU = len(k), len(users)
        self.HIST = {"val": tr, "test": pd.concat([tr, va])}
        self.TGT = {s: d.set_index("u").i.reindex(np.arange(self.NU)).fillna(-1).astype(int).values
                    for s, d in (("val", va), ("test", te))}
        vu = va.u.unique()
        bam = lambda u: int(hashlib.md5(f"{C.SEED}:{int(u)}".encode()).hexdigest()[:12], 16)  # noqa: E731
        lon = vu[np.argsort([bam(u) for u in users[vu]], kind="stable")][:C.VAL_USERS]
        self.US = {"val": np.sort(lon), "test": np.sort(te.u.values)}
        self.W = {s: self._wmat(self.HIST[s]) for s in self.HIST}
        self.SEEN = {s: self.W[s] > 0 for s in self.HIST}
        g = np.random.default_rng(C.SEED)
        neg_ = []
        for u in self.US["val"]:
            neg = np.where(~self.SEEN["val"][u])[0]
            neg = neg[neg != self.TGT["val"][u]]
            neg_.append(np.r_[self.TGT["val"][u], g.choice(neg, min(C.LR_NEG, len(neg)), replace=False)])
        self.NEG = np.array(neg_)
        self.KEYS = list(C.COURSE_KEYS)
        self.HAS = {f: np.array([bool(x) for x in v]) for f, v in CH.items()}
        self.PAIRS = [(a, b) for a in self.KEYS for b in self.KEYS]
        self.PKEYS = list(PCH)
        self.PPAIRS = [(h, b) for h in self.PKEYS for b in self.KEYS]
        self.PHAS = {h: np.array([bool(t) for t in v]) for h, v in PCH.items()}
        self.UNIQ = sorted({t for v in PCH.values() for t in v if t})
        pidx = {t: j for j, t in enumerate(self.UNIQ)}
        self.PIX = {h: np.array([pidx.get(t, len(self.UNIQ)) for t in v]) for h, v in PCH.items()}
        self.R: dict[str, dict] = {}
        say(f"{self.NU:,} người | {self.NI} khóa | val {len(self.US['val']):,} | test {len(self.US['test']):,} | "
            f"hồ sơ: {self.PKEYS}")

    def _wmat(self, h):
        h = h.sort_values(["u", "ngay", "ord"])
        w = 0.5 ** h.groupby("u").cumcount(ascending=False).values
        M = np.zeros((self.NU, self.NI), np.float32)
        M[h.u.values, h.i.values] = w
        return M

    # ---- tiện ích
    def z(self, S, s):
        return zt(S, self.SEEN[s][self.US[s]])

    def ndcg(self, Z, s):
        us = self.US[s]
        return float(nd(rank_of(Z, self.SEEN[s][us], self.TGT[s][us])).mean())

    def record(self, key, Zv, Zt):
        us = self.US["test"]
        rt = rank_of(Zt, self.SEEN["test"][us], self.TGT["test"][us])
        self.R[key] = {"Zv": Zv, "Zt": Zt, "rt": rt, "val": self.ndcg(Zv, "val"), "test": metrics(rt)}
        say(f"  {key:<10} val nDCG@10 {self.R[key]['val']:.4f} | test {self.R[key]['test']['nDCG@10']:.4f}")

    def comp(self, G, gop=None):
        """Ô lịch sử: chọn gộp tổng / max trên val (nếu chưa cho) → (gop, z_val)."""
        uv = self.US["val"]
        if gop is None:
            v = {g: self.ndcg(agg(G, self.W["val"][uv], g), "val") for g in ("tong", "max")}
            gop = max(v, key=v.get)
        return gop, self.z(agg(G, self.W["val"][uv], gop), "val")

    def comp_test(self, G, gop):
        return self.z(agg(G, self.W["test"][self.US["test"]], gop), "test")

    def logreg(self, Zv_list):
        Xv = np.stack([np.take_along_axis(z.astype(np.float32), self.NEG, 1) for z in Zv_list], 2).reshape(-1, len(Zv_list))
        y = np.tile(np.r_[1.0, np.zeros(self.NEG.shape[1] - 1)], self.NEG.shape[0])
        return LogisticRegression(max_iter=C.LR_MAX_ITER, C=C.LR_C).fit(Xv, y).coef_[0].astype(float)

    # ====================================================== CF
    def run_cf(self):
        t0 = time.time()
        tr, va, te = self.tr, self.va, self.te
        ALL = pd.concat([tr, va, te])[["u", "i", "ngay", "ord"]].sort_values(["u", "ngay", "ord"]).reset_index(drop=True)
        ALL["d"] = pd.to_datetime(ALL.ngay)
        TD = {s: pd.to_datetime(d.set_index("u").ngay).reindex(np.arange(self.NU)) for s, d in (("val", va), ("test", te))}
        BK = {s: TD[s].dt.to_period("Q").dt.start_time.values for s in TD}
        cache = {}

        def bucket(st):
            if st not in cache:
                h = ALL[ALL.d < st]
                S_, pop_, _ = CF.itemknn_pop(h, self.NU, self.NI)
                cache[st] = (S_, pop_)
            return cache[st]

        out = {n: {} for n in ("itemknn", "pop")}
        for s in ("val", "test"):
            us = self.US[s]; bk = BK[s][us]
            res = {n: np.zeros((len(us), self.NI), np.float32) for n in out}
            for st in np.unique(bk):
                j = np.where(bk == st)[0]
                S, pop = bucket(st)
                Wd = self.W[s][us[j]]
                res["itemknn"][j], res["pop"][j] = Wd @ S, pop[None]
            for n in out:
                out[n][s] = self.z(res[n], s)
        for n in ("itemknn", "pop"):
            self.record(n, out[n]["val"], out[n]["test"])
        say(f"  ItemKNN / Phổ biến theo quý: {time.time() - t0:.0f}s ({len(cache)} quý)")

        # BPR / NCF: chọn cấu hình trên val (như notebook: người có đáp án val sau mốc NCF_CUT)
        CUT = np.datetime64(pd.Timestamp(NCF_CUT))
        sel = np.sort(np.intersect1d(np.where(TD["val"].values >= CUT)[0], np.arange(self.NU)))
        if len(sel) < 200:
            sel = self.US["val"]
        h_sel = pd.concat([ALL[ALL.d.values < CUT][["u", "i"]], tr[tr.u.isin(sel)][["u", "i"]]]).drop_duplicates()

        def ev(model, us=sel):
            S = model.score_all(us)
            return float(nd(rank_of(S, self.SEEN["val"][us], self.TGT["val"][us])).mean())

        self.cf_choice = {}
        for kind in ("bpr", "ncf"):
            t1 = time.time()
            cands = []
            for c in C.NCF_GRID:
                _, v, ep = CF.train_cf(kind, h_sel.u.values, h_sel.i.values, self.NU, self.NI, c["f"], c["wd"], C.NCF_EPOCHS, ev)
                cands.append({**c, "val": v, "epochs": max(1, ep)})
                say(f"    {kind} f={c['f']} wd={c['wd']}: val {v:.4f} @ epoch {ep}")
            best = max(cands, key=lambda r: r["val"])
            self.cf_choice[kind] = {"grid": cands, "best": best}
            Z = {}
            for s in ("val", "test"):
                h = self.HIST[s][["u", "i"]].drop_duplicates()
                m = CF.train_cf(kind, h.u.values, h.i.values, self.NU, self.NI, best["f"], best["wd"], best["epochs"])[0]
                Z[s] = self.z(m.score_all(self.US[s]), s)
            self.record(kind, Z["val"], Z["test"])
            say(f"  {kind}: chọn f={best['f']} wd={best['wd']} epochs={best['epochs']} ({time.time() - t1:.0f}s)")

    # ====================================================== từ vựng
    def run_lexical(self):
        t0 = time.time()
        CV = CountVectorizer(dtype=np.float32, **C.TOK_CH).fit([t for f in self.KEYS for t in self.CH[f] if t] + self.UNIQ)
        C_CH = {f: CV.transform(self.CH[f]).tocsr() for f in self.KEYS}
        PQ = binq(CV.transform(self.UNIQ + [""]).tocsr())
        best = None
        for k1, b in C.BM25_GRID:
            Gs = {(a, b_): fill(dense(binq(C_CH[a]) @ bm25_D(C_CH[b_], k1, b).T), self.HAS[a], self.HAS[b_])
                  for a, b_ in self.PAIRS}
            comps = {p: self.comp(G) for p, G in Gs.items()}
            v = self.ndcg(sum(z for _, z in comps.values()), "val")
            say(f"    BM25 k1={k1} b={b}: val nDCG@10 (tổng 36 ô) {v:.4f}")
            if best is None or v > best[0]:
                best = (v, (k1, b), Gs, comps)
        _, (K1, B), Gs, comps = best
        D = {b_: bm25_D(C_CH[b_], K1, B) for b_ in self.KEYS}

        def S_prof(h, b_, us):
            return dense(PQ[self.PIX[h][us]] @ D[b_].T)

        self.lex = {"CV": CV, "C_CH": C_CH, "D": D, "k1": K1, "b": B}
        self._fit_family("lexical", Gs, comps, S_prof)
        say(f"  Từ vựng: k1={K1} b={B} | {len(CV.vocabulary_):,} thuật ngữ | {time.time() - t0:.0f}s")

    # ====================================================== ngữ nghĩa
    def run_semantic(self):
        t0 = time.time()
        E = {f: semantic_encoder.encode(self.CH[f]) for f in self.KEYS}
        PU = semantic_encoder.encode(self.UNIQ + [""])
        say(f"    e5-base-v2: {sum(len(v) for v in self.CH.values())} chunk khóa + {len(self.UNIQ)} chunk hồ sơ "
            f"({time.time() - t0:.0f}s)")
        Gs = {(a, b): fill(E[a] @ E[b].T, self.HAS[a], self.HAS[b]) for a, b in self.PAIRS}
        comps = {p: self.comp(G) for p, G in Gs.items()}

        def S_prof(h, b_, us):
            return (PU[self.PIX[h][us]] @ E[b_].T).astype(np.float32)

        self.sem = {"E": E}
        self._fit_family("semantic", Gs, comps, S_prof)
        say(f"  Ngữ nghĩa: {time.time() - t0:.0f}s")

    def _fit_family(self, fam, Gs, comps, S_prof):
        """36 ô lịch sử + ô hồ sơ → hồi quy logistic trên val → điểm z val / test (2 lượt để tiết kiệm bộ nhớ)."""
        feats, Zv = [], []
        for (a, b), (gop, z) in comps.items():
            feats.append({"side": "course", "q": a, "d": b, "agg": gop})
            Zv.append(z)
        prof_val = {}
        for h, b in self.PPAIRS:
            us = self.US["val"]
            S = S_prof(h, b, us)
            m = self.PHAS[h][us][:, None] & self.HAS[b][None, :]
            if m.any() and (~m).any():
                S[~m] = S[m].mean()
            feats.append({"side": "profile", "q": h, "d": b, "agg": None})
            Zv.append(self.z(S, "val"))
            prof_val[(h, b)] = S
        coef = self.logreg(Zv)
        Sv = sum(c * z for c, z in zip(coef, Zv))
        # test
        St = np.zeros((len(self.US["test"]), self.NI), np.float32)
        for c, f in zip(coef, feats):
            if f["side"] == "course":
                zt_ = self.comp_test(Gs[(f["q"], f["d"])], f["agg"])
            else:
                us = self.US["test"]
                S = S_prof(f["q"], f["d"], us)
                m = self.PHAS[f["q"]][us][:, None] & self.HAS[f["d"]][None, :]
                f["fill"] = float(S[m].mean()) if m.any() else 0.0      # giá trị fill dùng lúc phục vụ
                if m.any() and (~m).any():
                    S[~m] = f["fill"]
                zt_ = self.z(S, "test")
            St += c * zt_
        for c, f in zip(coef, feats):
            f["coef"] = float(c)
        setattr(self, f"{fam}_features", feats)
        self.record(fam, self.z(Sv, "val"), self.z(St, "test"))

    # ====================================================== lai
    def run_hybrid(self):
        cf4 = list(C.CF_COMPONENTS)
        for key, ts in (("cf", cf4), ("hybrid", [*cf4, "lexical", "semantic"]),
                        ("cf_lexical", [*cf4, "lexical"]), ("cf_semantic", [*cf4, "semantic"])):
            Zv = self.z(sum(self.R[t]["Zv"] for t in ts), "val")
            Zt = self.z(sum(self.R[t]["Zt"] for t in ts), "test")
            self.record(key, Zv, Zt)

    def report(self) -> dict:
        us = self.US["test"]
        nh = self.SEEN["test"][us].sum(1)
        prof = np.any([self.PHAS[h][us] for h in self.PKEYS], 0)
        groups = {"all": np.ones(len(us), bool), "history_1_2": (nh >= 1) & (nh <= 2), "history_3_4": (nh >= 3) & (nh <= 4),
                  "history_5_plus": nh >= 5, "has_profile": prof, "no_profile": ~prof}
        out = {"methods": {}, "groups": {g: int(m.sum()) for g, m in groups.items()}, "paired": []}
        for key, r in self.R.items():
            out["methods"][key] = {"val_ndcg10": round(r["val"], 4), **{f"test_{k}": round(v, 4) for k, v in r["test"].items()},
                                   "by_group": {g: round(float(nd(r["rt"][m]).mean()), 4) for g, m in groups.items() if m.any()}}
        for a, b in (("hybrid", "cf"), ("hybrid", "lexical"), ("hybrid", "semantic"), ("hybrid", "itemknn"),
                     ("semantic", "lexical"), ("cf", "itemknn"), ("cf_lexical", "cf"), ("cf_semantic", "cf")):
            d = nd(self.R[a]["rt"]) - nd(self.R[b]["rt"])
            lo, hi = bootstrap_ci(d)
            out["paired"].append({"a": a, "b": b, "diff": round(float(d.mean()), 4), "ci95": [round(lo, 4), round(hi, 4)],
                                  "significant": lo > 0 or hi < 0})
        return out


# ====================================================================== xuất bản
def publish(X: Experiment, report: dict, data_dir: Path) -> str:
    from scripts.publish_hybrid import publish_model
    return publish_model(X, report, data_dir)


STATE_KEYS = ("k", "tr", "va", "te", "NI", "US", "CH", "PKEYS", "lex", "sem", "lexical_features", "semantic_features",
              "cf_choice")


def save_state(X: Experiment, path: Path) -> None:
    """Lưu phần cần cho xuất bản → chạy lại `--publish-from` khi bước ghi DB lỗi mà không phải huấn luyện lại."""
    import pickle
    with open(path, "wb") as f:
        pickle.dump({k: getattr(X, k) for k in STATE_KEYS}, f)


def save_scores(X: Experiment, path: Path) -> None:
    """Điểm z (người × khóa) của từng thành phần trên val / test + người, đáp án, khóa đã học – đầu vào của tầng xếp
    hạng thứ hai (scripts/build_ranker.py), không phải huấn luyện lại các thành phần."""
    arr = {}
    for key in (*C.COMPONENTS, "pop", "hybrid"):
        arr[f"Zv_{key}"] = X.R[key]["Zv"].astype(np.float32)
        arr[f"Zt_{key}"] = X.R[key]["Zt"].astype(np.float32)
    for s_ in ("val", "test"):
        arr[f"US_{s_}"] = X.US[s_]
        arr[f"TGT_{s_}"] = X.TGT[s_]
        arr[f"W_{s_}"] = X.W[s_]
    arr["NEG"] = X.NEG
    arr["users"] = X.users
    arr["course_ids"] = X.k.courseId.astype(str).to_numpy(dtype="U")
    np.savez_compressed(path, **arr)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(get_settings().data_dir))
    ap.add_argument("--no-publish", action="store_true")
    ap.add_argument("--publish-from", help="file trạng thái .pkl của một lần build trước (bỏ qua huấn luyện / đánh giá)")
    a = ap.parse_args()
    if a.publish_from:
        import pickle
        from types import SimpleNamespace
        st = Path(a.publish_from)
        X = SimpleNamespace(**pickle.load(open(st, "rb")))
        rep = json.loads(st.with_suffix(".json").read_text(encoding="utf-8"))
        say(f"Đã xuất bản phiên bản {publish(X, rep, Path(a.data).resolve())}")
        return
    torch.set_num_threads(max(1, torch.get_num_threads()))
    t0 = time.time()
    data_dir = Path(a.data).resolve()
    X = Experiment(*load_data(data_dir, dataset_profiles()))
    say("== CF"); X.run_cf()
    say("== Từ vựng (BM25 chunk)"); X.run_lexical()
    say("== Ngữ nghĩa (e5-base-v2 chunk)"); X.run_semantic()
    say("== Lai CombSUM"); X.run_hybrid()
    rep = X.report()
    rep["minutes"] = round((time.time() - t0) / 60, 1)
    out = ROOT / "logs" / f"hybrid_eval_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    save_state(X, out.with_suffix(".pkl"))
    save_scores(X, out.with_name(out.stem + "_scores.npz"))
    say(f"Báo cáo đánh giá: {out} (trạng thái: {out.with_suffix('.pkl').name})")
    for k, v in rep["methods"].items():
        say(f"  {k:<12} val {v['val_ndcg10']:.4f} | test nDCG@10 {v['test_nDCG@10']:.4f} HR@10 {v['test_HR@10']:.4f} "
            f"MRR {v['test_MRR']:.4f}")
    if not a.no_publish:
        ver = publish(X, rep, data_dir)
        say(f"Đã xuất bản phiên bản {ver}")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
