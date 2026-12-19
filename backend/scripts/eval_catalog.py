"""Đo ảnh hưởng của kích thước catalog lên thứ hạng khóa đáp án (so sánh trước / sau khi mở rộng 178 → 4.014 khóa).

    python -m scripts.eval_catalog --tag before     # chạy với phiên bản đang hoạt động, ghi logs/eval_catalog_<tag>.json
    python -m scripts.eval_catalog --tag after

Giao thức (đơn giản hóa từ build_hybrid, chỉ để SO SÁNH TƯƠNG ĐỐI hai catalog trên CÙNG người, CÙNG cách tính):
  - người: N người test chọn theo mã băm userId (cố định); lịch sử = lượt train + val; đáp án = khóa test;
  - độ phổ biến (phá hòa điểm): tính từ lượt train + val (không lộ đáp án);
  - Markov: đếm lượt chuyển từ lượt train + val (không lộ đáp án);
  - NCF (chế độ cf): vector người của mô hình phục vụ (huấn luyện trên TOÀN BỘ lượt học → lạc quan) – như nhau ở 2 lần đo;
  - hạng của đáp án trong mọi khóa chưa học (hòa điểm → hạng giữa), không lọc tiên quyết;
  - đáp án luôn là khóa cũ (lượt học chỉ có trên 178 khóa) → con số "after" đo việc 3.836 khóa mới chen vào Top-K.
Số tuyệt đối KHÔNG thay cho bảng kết quả của build_hybrid (docs/HYBRID_RECOMMENDER.md).

    python -m scripts.eval_catalog --tag rules --rules   # thêm: tác động của tái xếp hạng (chuỗi, kỹ năng, cấp độ)

--rules: với chế độ lai, đo Top-10 SAU tái xếp hạng của engine (3 biến thể: chỉ luật tiên quyết, chỉ cấp độ, cả hai) và
tỉ lệ khóa đáp án (khóa người học THỰC SỰ học tiếp) bị luật chặn – cho biết luật khắt khe đến đâu so với hành vi thật.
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
from sqlalchemy import select  # noqa: E402

from app.db import models as M  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services import hybrid_service as HS  # noqa: E402
from recsys.hybrid import config as C  # noqa: E402
from recsys.hybrid.core import bootstrap_ci, metrics, nd  # noqa: E402
from recsys.hybrid.engine import HybridContext, HybridEngine  # noqa: E402
from recsys.hybrid.markov import MarkovModel  # noqa: E402

log = logging.getLogger("eval_catalog")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--users", type=int, default=2000)
    ap.add_argument("--rules", action="store_true", help="đo thêm tác động của tái xếp hạng (chế độ lai)")
    a = ap.parse_args()
    t0 = time.time()
    with SessionLocal() as db:
        B = HS.load_bundle(db)
        cat = HS.catalog(db)
        rows = db.execute(select(M.Interaction.user_id, M.User.dataset_user_id, M.Course.course_key, M.Course.vector_index,
                                 M.Interaction.interaction_date, M.Interaction.dataset_split, M.Interaction.id)
                          .join(M.User, M.User.id == M.Interaction.user_id).join(M.Course, M.Course.id == M.Interaction.course_id)
                          .where(M.Interaction.source == "dataset")).all()
        profiles = {}
    df = pd.DataFrame(rows, columns=["uid", "duid", "ck", "vi", "date", "split", "iid"])
    hist = df[df.split.isin(["train", "val"])]
    h = pd.DataFrame({"i": hist.vi.values, "u": pd.factorize(hist.uid)[0]})
    pop = np.log1p(np.bincount(h.i.values, minlength=B.n_items)).astype(np.float32)
    mk = MarkovModel.from_history(pd.DataFrame({"u": hist.uid.values, "i": hist.vi.values, "ngay": hist.date.values,
                                                "ord": hist.iid.values}), B.n_items)
    eng = HybridEngine(B, cat, pop, mk)
    test = df[df.split == "test"].drop_duplicates("uid")
    bam = lambda u: int(hashlib.md5(f"{C.SEED}:{int(u)}".encode()).hexdigest()[:12], 16)  # noqa: E731
    test = test.assign(h=test.duid.map(bam)).sort_values("h").head(a.users)
    hist_by = {u: g.sort_values(["date", "iid"]) for u, g in hist.groupby("uid")}
    with SessionLocal() as db:
        for u in test.uid:
            p = db.get(M.LearnerProfile, int(u))
            texts, _ = HS.profile_chunk_texts(db, p)
            profiles[u] = texts
    ranks = {m: [] for m in C.MODES}
    VARIANTS = {"prereq": True}
    top10 = {v: [] for v in VARIANTS}
    blocked = {"chain": 0, "skills": 0, "none": 0}
    for r in test.itertuples():
        g = hist_by.get(r.uid)
        ctx = HybridContext(history=[(ck, str(d)) for ck, d in zip(g.ck, g.date)] if g is not None else [],
                            profile_chunks=profiles[r.uid], dataset_user_id=int(r.duid), cache_key=f"e{r.uid}")
        X = eng.compute(ctx, need_ncf=True)
        unseen = ~X["seen"][0]
        for m in C.MODES:
            s = eng.mode_score(X, m)
            ts = s[r.vi]
            x = s[unseen]
            ranks[m].append(float((x > ts).sum() + ((x == ts).sum() - 1) / 2 + 1))
        if a.rules:
            hidx = X["hidx"]
            g = eng.gate(int(r.vi), set(hidx), eng.covered_skills(ctx, hidx), None, True)
            blocked[g["kind"] if g else "none"] += 1
            for v, pr in VARIANTS.items():
                res = eng.recommend(ctx, k=10, mode="hybrid", apply_prereq=pr, explain_top=0, precomputed=X)
                top10[v].append(next((it["rank"] for it in res["items"] if it["idx"] == int(r.vi)), 0))
    out = {"tag": a.tag, "version": B.version, "n_items": B.n_items, "n_users": len(test),
           "note": "lịch sử = train+val; độ phổ biến + Markov từ train+val; NCF = mô hình phục vụ (lạc quan); không lọc tiên quyết",
           "methods": {}, "seconds": round(time.time() - t0)}
    for m, rk in ranks.items():
        rk = np.array(rk)
        out["methods"][m] = {k: round(v, 4) for k, v in metrics(rk).items()}
        out["methods"][m]["median_rank"] = float(np.median(rk))
    out["ranks"] = {m: v for m, v in ranks.items()}
    if a.rules:
        n_u = len(test)
        rk0 = np.array(ranks["hybrid"])
        out["rules"] = {"target_blocked": {k_: round(v / n_u, 4) for k_, v in blocked.items()},
                        "hybrid_no_rules": {"nDCG@10": round(float(np.where(rk0 <= 10, 1 / np.log2(rk0 + 1), 0).mean()), 4),
                                            "HR@10": round(float((rk0 <= 10).mean()), 4)}}
        for v, rr in top10.items():
            rr = np.array(rr)
            out["rules"][v] = {"nDCG@10": round(float(np.where(rr > 0, 1 / np.log2(rr + 1), 0).mean()), 4),
                               "HR@10": round(float((rr > 0).mean()), 4)}
        log.info("Luật: đáp án bị chặn %s", out["rules"]["target_blocked"])
        for v in ("hybrid_no_rules", *VARIANTS):
            log.info("  %-15s nDCG@10 %.4f HR@10 %.4f", v, out["rules"][v]["nDCG@10"], out["rules"][v]["HR@10"])
    out["users"] = [int(u) for u in test.uid]
    p = ROOT / "logs" / f"eval_catalog_{a.tag}.json"
    p.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    for m, v in out["methods"].items():
        log.info("%-9s nDCG@10 %.4f HR@10 %.4f MRR %.4f hạng trung vị %.1f", m, v["nDCG@10"], v["HR@10"], v["MRR"], v["median_rank"])
    other = ROOT / "logs" / ("eval_catalog_before.json" if a.tag != "before" else "eval_catalog_after.json")
    if other.exists() and a.tag != "before":
        o = json.loads(other.read_text(encoding="utf-8"))
        if o["users"] == out["users"]:
            for m in C.MODES:
                d = nd(np.array(out["ranks"][m])) - nd(np.array(o["ranks"][m]))
                lo, hi = bootstrap_ci(d)
                log.info("Δ nDCG@10 %-9s (%s − before) %+.4f  KTC95%% [%+.4f; %+.4f]", m, a.tag, d.mean(), lo, hi)
    log.info("Ghi %s (%.0fs)", p, time.time() - t0)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
