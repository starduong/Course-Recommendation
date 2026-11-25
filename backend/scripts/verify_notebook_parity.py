"""Kiểm chứng: các thành phần trong recsys/ tái lập đúng số liệu của Baseline_Final.ipynb.

    python -m scripts.verify_notebook_parity            # BM25, BGE (val) + Chuyển tiếp (test)
    python -m scripts.verify_notebook_parity --profile  # thêm thành phần Hồ sơ (mã hóa 5.000 hồ sơ, vài phút trên CPU)

Giao thức giống notebook (ô 3): val = 5.000 người chọn ngẫu nhiên seed 0, lịch sử = train;
test = toàn bộ 14.237 người, lịch sử = train + val; xếp hạng cả 178 khóa, bỏ khóa đã học.
Kết quả ghi vào artifacts/parity_report.json.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from recsys import artifacts as A  # noqa: E402
from recsys.components import history_matrix, metrics, profile_text, ranks  # noqa: E402

log = logging.getLogger("parity")

# Số liệu in trong output của notebook
EXPECTED = {
    ("BM25", "val"): {"nDCG@10": 0.5029, "HR@10": 0.7374, "MRR": 0.4351},
    ("BGE", "val"): {"nDCG@10": 0.4360, "HR@10": 0.7134, "MRR": 0.3571},
    ("Ho so", "val"): {"nDCG@10": 0.1410, "HR@10": 0.3080, "MRR": 0.1130},
    ("Chuyen tiep", "test"): {"nDCG@10": 0.6225, "HR@10": 0.7739, "MRR": 0.5814},
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT.parents[1] / "data_Final"))
    ap.add_argument("--art", default=str(ROOT / "artifacts"))
    ap.add_argument("--profile", action="store_true")
    a = ap.parse_args()
    data = Path(a.data)
    art = A.load(Path(a.art), verify_hash=True)

    k = pd.read_csv(data / "khoa_hoc.csv", low_memory=False)
    tr, va, te = (pd.read_csv(data / f"{s}.csv") for s in ("train", "val", "test"))
    cid = pd.Series(np.arange(len(k)), index=k.courseId)
    users = np.sort(te.userId.unique())
    uid = pd.Series(np.arange(len(users)), index=users)
    for d in (tr, va, te):
        d["u"], d["i"] = d.userId.map(uid).values, d.courseId.map(cid).values
    NU, NI = len(users), len(k)
    HIST = {"val": tr, "test": pd.concat([tr, va])}
    TGT = {s: d.set_index("u").i.reindex(np.arange(NU)).fillna(-1).astype(int).values for s, d in (("val", va), ("test", te))}
    rng = np.random.default_rng(0)
    US = {"val": np.sort(rng.choice(va.u.unique(), min(5000, va.u.nunique()), replace=False)), "test": np.sort(te.u.values)}
    W = {s: history_matrix(HIST[s], NU, NI) for s in HIST}
    SEEN = {s: W[s] > 0 for s in HIST}

    def evaluate(S, s):
        us = US[s]
        return metrics(ranks(S, SEEN[s][us], TGT[s][us]))

    res = {}
    res[("BM25", "val")] = evaluate(W["val"][US["val"]] @ art.G_bm25, "val")
    res[("BGE", "val")] = evaluate(W["val"][US["val"]] @ art.G_bge, "val")

    # Chuyển tiếp theo quý (ô 11): chỉ dùng các cặp liên tiếp xảy ra trước ngày đầu quý của khóa cần đoán
    ALL = pd.concat([tr, va, te])[["u", "i", "ngay", "courseId"]].sort_values(["u", "ngay", "courseId"]).reset_index(drop=True)
    ALL["d"] = pd.to_datetime(ALL.ngay)
    nx = ALL.groupby("u").i.shift(-1)
    m_ = nx.notna()
    PAIRS = pd.DataFrame({"a": ALL.i[m_].values, "b": nx[m_].astype(int).values, "d": ALL.groupby("u").d.shift(-1)[m_].values})
    tdate = pd.to_datetime(te.set_index("u").ngay).reindex(np.arange(NU))
    bucket = tdate.dt.to_period("Q").dt.start_time.values
    us = US["test"]
    S = np.zeros((len(us), NI), np.float32)
    bk = bucket[us]
    for st in np.unique(bk):
        q = PAIRS[PAIRS.d < st]
        M = np.zeros((NI, NI), np.float32)
        np.add.at(M, (q.a.values, q.b.values), 1)
        P = M / M.sum(1, keepdims=True).clip(1)
        j = np.where(bk == st)[0]
        S[j] = W["test"][us[j]] @ P
    res[("Chuyen tiep", "test")] = evaluate(S, "test")

    if a.profile:
        from recsys.encoder import TextEncoder
        HS = pd.read_csv(data / "nguoi_hoc.csv").set_index("userId").reindex(users)
        txt = np.array([profile_text(r.nganh, r.so_thich, r.muc_tieu_nghe_nghiep) for r in HS.itertuples()])
        uv = US["val"]
        has = np.array([len(t) > 0 for t in txt[uv]])
        Pv = np.zeros((len(uv), art.E.shape[1]), np.float32)
        log.info("Mã hóa %d hồ sơ...", has.sum())
        Pv[has] = TextEncoder().encode(list(txt[uv][has]), batch_size=64)
        res[("Ho so", "val")] = evaluate(Pv @ art.E.T, "val")

    rows = []
    for key, m in res.items():
        exp = EXPECTED[key]
        rows.append({"method": key[0], "split": key[1], **{f"{mk}": round(m[mk], 4) for mk in exp},
                     **{f"{mk}_notebook": v for mk, v in exp.items()},
                     "abs_diff_nDCG@10": round(abs(m["nDCG@10"] - exp["nDCG@10"]), 4)})
    df = pd.DataFrame(rows)
    print(df.to_string(index=False))
    (Path(a.art) / "parity_report.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
