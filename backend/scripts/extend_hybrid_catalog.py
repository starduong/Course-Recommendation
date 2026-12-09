"""Mở rộng mô hình lai đang hoạt động sang catalog mới (178 → 4.014 khóa, 07/12/2026) rồi xuất bản phiên bản mới.

    python -m scripts.extend_hybrid_catalog            # mã hóa chunk mới + BM25 mới + xuất bản (kích hoạt)
    python -m scripts.extend_hybrid_catalog --dry-run  # chỉ tính, không ghi DB
    python -m scripts.extend_hybrid_catalog --from-build logs/hybrid_eval_<ts>.pkl
        # nguồn tham số = một lần build_hybrid --no-publish trên data_Final (178 khóa) thay cho phiên bản đang hoạt động:
        # k1/b, cách gộp, hệ số hồi quy, kết quả val/test lấy từ lần build đó; BPR-MF / NCF huấn luyện lại cho phục vụ
        # (cấu hình đã chọn trên val, toàn bộ lượt học) – dùng khi đổi cách dựng chunk (vd. chunk nghề = mô tả O*NET).

Vì sao KHÔNG huấn luyện lại (build_hybrid) trên 4.014 khóa: lượt học (train/val/test của data_Final) chỉ có trên 178 khóa
cũ – không có dữ liệu để chọn lại tham số cho khóa mới, và ma trận người × khóa / khóa × khóa của quy trình notebook
(14.237 × 4.014, 72 × 4.014²) cần > 10 GB RAM. Cách làm giữ nguyên phương pháp:

  GIỮ NGUYÊN (đã chọn trên val của data_Final, phiên bản đang hoạt động): k1/b của BM25, cách gộp tổng/max từng ô,
    hệ số hồi quy logistic của 36 ô + ô hồ sơ, BPR-MF / NCF (artifact chép sang, chỉ có vector cho 178 khóa cũ).
  TÍNH LẠI TRÊN CATALOG MỚI (cùng công thức, không tham số mới):
    - chunk 6 key cho mọi khóa (course_chunks);
    - từ vựng: CountVectorizer(TOK_CH) fit trên mọi chunk khóa + văn bản hồ sơ (như build_hybrid) → IDF / độ dài TB của
      BM25 tính trên 4.014 khóa (thuật ngữ của khóa mới có trong từ điển);
    - ngữ nghĩa: vector e5-base-v2 của chunk (chunk cũ có content_sha1 trùng → tái dùng vector trong DB);
    - giá trị fill: ô khóa × khóa (trung bình toàn ma trận – `fill`) và ô hồ sơ (trung bình trên người học của dữ liệu,
      như build_hybrid tính trên người test) – lưu vào config["pair_fill"] / fusion_weights.fill_value.
  KHÔNG ĐÁNH GIÁ LẠI: metrics của phiên bản mới = metrics của phiên bản nguồn (đo trên 178 khóa), ghi rõ trong
    config["catalog"]; xem docs/HYBRID_RECOMMENDER.md mục "Catalog 4.014 khóa".
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from pgvector import SparseVector  # noqa: E402
from sklearn.feature_extraction.text import CountVectorizer  # noqa: E402
from sqlalchemy import delete, select, text, update  # noqa: E402
from sqlalchemy.dialects.postgresql import insert  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db import models as M  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from recsys.hybrid import config as C  # noqa: E402
from recsys.hybrid.core import binq, bm25_D, course_chunks  # noqa: E402

log = logging.getLogger("extend_hybrid_catalog")


def sha1(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def encode_resumable(texts: list[str], cache: Path, step: int = 512) -> dict[str, np.ndarray]:
    """e5 cho các văn bản (duy nhất) chưa có vector; lưu tạm theo lô vào `cache` để chạy tiếp nếu bị ngắt."""
    from recsys.hybrid.encoder import semantic_encoder
    done: dict[str, np.ndarray] = {}
    if cache.exists():
        z = np.load(cache, allow_pickle=False)
        done = dict(zip(z["keys"].tolist(), z["E"]))
    todo = [t for t in dict.fromkeys(texts) if t and sha1(t) not in done]
    log.info("e5: %d văn bản cần mã hóa (%d đã có trong cache tạm)", len(todo), len(done))
    t0 = time.time()
    for a in range(0, len(todo), step):
        part = todo[a:a + step]
        V = semantic_encoder.encode(part)
        done.update({sha1(t): v for t, v in zip(part, V)})
        np.savez(cache, keys=np.array(list(done)), E=np.stack(list(done.values())))
        n = a + len(part)
        log.info("  e5 %d/%d (%.0fs, còn ~%.0f phút)", n, len(todo), time.time() - t0,
                 (time.time() - t0) / n * (len(todo) - n) / 60)
    return done


def load_build(path: Path) -> dict:
    """Trạng thái build_hybrid (--no-publish): hệ số / cấu hình chọn trên val của data_Final + báo cáo val/test."""
    import pickle
    from types import SimpleNamespace
    X = SimpleNamespace(**pickle.load(open(path, "rb")))
    report = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    feats = [{"family": fam, "query_side": f["side"], "query_chunk": f["q"], "doc_chunk": f["d"], "position": pos,
              "aggregation": f["agg"], "coef": float(f["coef"])}
             for fam, fs in (("lexical", X.lexical_features), ("semantic", X.semantic_features)) for pos, f in enumerate(fs)]
    config = {"course_chunks": list(C.COURSE_KEYS), "profile_chunks": list(X.PKEYS),
              "cf_grid": {k: v["grid"] for k, v in X.cf_choice.items()}, "val_users": len(X.US["val"]),
              "test_users": len(X.US["test"]), "lr": {"negatives": C.LR_NEG, "C": C.LR_C},
              "trained_from": str(path.name), "profile_career_text": "onet_occupations.description (mô tả nghề O*NET)"}
    return {"X": X, "report": report, "features": feats, "k1": float(X.lex["k1"]), "b": float(X.lex["b"]),
            "n_cf": int(X.NI), "config": config}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--from-build", help="file trạng thái .pkl của build_hybrid --no-publish (kèm .json cùng tên)")
    ap.add_argument("--ranker", help="logs/ranker_<ts>.json của build_ranker --save (tầng xếp hạng 2 + MMR); phải học "
                                     "trên điểm của CÙNG lần build với --from-build")
    ap.add_argument("--mmr", type=float, help="chỉ bật đa dạng hóa MMR với λ này (không kèm tầng 2) – λ chọn trên val "
                                              "(build_ranker) và kiểm tra trên catalog mở rộng, xem docs/RANKER.md")
    a = ap.parse_args()
    s = get_settings()
    t0 = time.time()
    k = pd.read_csv(Path(s.data_dir) / "khoa_hoc.csv", low_memory=False)
    hs = pd.read_csv(Path(s.data_dir) / "nguoi_hoc.csv")
    keys = k.courseId.tolist()
    n = len(keys)

    with SessionLocal() as db:
        src = db.scalar(select(M.RecModelVersion).where(M.RecModelVersion.is_active))
        if src is None:
            raise SystemExit("Chưa có phiên bản mô hình lai đang hoạt động (chạy build_hybrid trước)")
        courses = {c.course_key: c for c in db.scalars(select(M.Course))}
        if len(courses) != n or any(courses.get(c) is None or courses[c].vector_index != i for i, c in enumerate(keys)):
            raise SystemExit("courses trong DB khác khoa_hoc.csv (thứ tự vector_index) – chạy migrate_catalog apply trước")
        em = db.get(M.EmbeddingModel, src.embedding_model_id)
        feats_src = [{"family": f.family, "query_side": f.query_side, "query_chunk": f.query_chunk,
                      "doc_chunk": f.doc_chunk, "position": f.position, "aggregation": f.aggregation, "coef": f.coef}
                     for f in db.scalars(select(M.FusionWeight).where(M.FusionWeight.model_version_id == src.id)
                                         .order_by(M.FusionWeight.position))]
        from app.services.hybrid_service import dataset_profile_chunks
        profiles = dataset_profile_chunks(db)
        # vector e5 đã có (theo content_sha1 của chunk)
        have = {sha: np.asarray(v, np.float32) for sha, v in db.execute(
            select(M.CourseChunkEmbedding.content_sha1, M.CourseChunkEmbedding.vector)
            .where(M.CourseChunkEmbedding.model_id == em.id))}
    build = None
    if a.from_build:
        build = load_build(Path(a.from_build))
        feats_src = build["features"]
    src_dir = s.artifacts_dir / src.artifact_dir
    n_cf = build["n_cf"] if build else int(src.config.get("catalog", {}).get("n_cf_items") or src.config["cf"].get("n_items") or
               len(src.config.get("catalog", {}).get("course_ids", [])) or 0)
    if not n_cf and not build:
        import torch
        n_cf = int(torch.load(src_dir / "bpr.pt", map_location="cpu", weights_only=True)["I.weight"].shape[0])
    k1, b = (build["k1"], build["b"]) if build else (src.bm25_k1, src.bm25_b)
    log.info("Nguồn: %s (k1=%s b=%s, %d hệ số, CF %d khóa) → catalog %d khóa",
             a.from_build or src.version, k1, b, len(feats_src), n_cf, n)

    # ---------------------------------------------------------------- chunk
    ch = [course_chunks(r.ten, r.ky_nang_dat_duoc, r.muc_tieu_hoc_tap, r.yeu_cau_dau_vao, r.mo_ta, r.noi_dung)
          for r in k.itertuples()]
    CH = {key: [c[key] for c in ch] for key in C.COURSE_KEYS}
    HAS = {key: np.array([bool(t) for t in v]) for key, v in CH.items()}
    # chunk hồ sơ của người trong dữ liệu: cùng hàm với lúc phục vụ (nghề = mô tả O*NET của mã nghề)
    pkeys = sorted({f["query_chunk"] for f in feats_src if f["query_side"] == "profile"})
    PCH = {h: [profiles.get(int(u), {}).get(h, "") for u in hs.userId] for h in pkeys}
    PCH = {h: v for h, v in PCH.items() if any(v)}
    UNIQ = sorted({t for v in PCH.values() for t in v if t})

    # ---------------------------------------------------------------- từ vựng
    CV = CountVectorizer(dtype=np.float32, **C.TOK_CH).fit([t for f in C.COURSE_KEYS for t in CH[f] if t] + UNIQ)
    C_CH = {f: CV.transform(CH[f]).tocsr() for f in C.COURSE_KEYS}
    D = {f: bm25_D(C_CH[f], k1, b) for f in C.COURSE_KEYS}
    Q = {f: binq(C_CH[f]) for f in C.COURSE_KEYS}
    V = len(CV.vocabulary_)
    log.info("Từ vựng: %d thuật ngữ (phiên bản nguồn: %d)", V, src.vocab_size)

    # ---------------------------------------------------------------- ngữ nghĩa
    cache = ROOT / "logs" / "_e5_extend_cache.npz"
    need = [t for f in C.COURSE_KEYS for t in CH[f] if t and sha1(t) not in have] + [t for t in UNIQ]
    enc = encode_resumable(need, cache)
    vec = lambda t: have.get(sha1(t), enc.get(sha1(t)))  # noqa: E731
    E = {f: np.stack([vec(t) if t else np.zeros(C.SEM_DIM, np.float32) for t in CH[f]]).astype(np.float32)
         for f in C.COURSE_KEYS}
    PU = np.stack([enc[sha1(t)] for t in UNIQ]).astype(np.float32)
    reused = sum(1 for f in C.COURSE_KEYS for t in CH[f] if t and sha1(t) in have)
    log.info("e5: %d chunk tái dùng vector trong DB, %d chunk mới", reused, sum(HAS[f].sum() for f in HAS) - reused)

    # ---------------------------------------------------------------- giá trị fill
    def raw_rows(fam, qa, db_, rows):
        if fam == "lexical":
            return (Q[qa][rows] @ D[db_].T).toarray().astype(np.float32)
        return (E[qa][rows] @ E[db_].T).astype(np.float32)

    pair_fill = {"lexical": {}, "semantic": {}}
    for fam in pair_fill:
        for qa in C.COURSE_KEYS:
            ra = np.where(HAS[qa])[0]
            for db_ in C.COURSE_KEYS:
                tot, cnt = 0.0, 0
                for b0 in range(0, len(ra), 512):
                    G = raw_rows(fam, qa, db_, ra[b0:b0 + 512])[:, HAS[db_]]
                    tot, cnt = tot + float(G.sum(dtype=np.float64)), cnt + G.size
                pair_fill[fam][f"{qa}|{db_}"] = tot / cnt if cnt else 0.0
    PQ = binq(CV.transform(UNIQ).tocsr())
    pidx = {t: j for j, t in enumerate(UNIQ)}
    prof_fill = {}
    for fam in ("lexical", "semantic"):
        for h, texts in PCH.items():
            cnt = pd.Series([t for t in texts if t]).value_counts()
            j = np.array([pidx[t] for t in cnt.index]); w = cnt.values.astype(np.float64)
            for db_ in C.COURSE_KEYS:
                S = (PQ[j] @ D[db_].T).toarray() if fam == "lexical" else PU[j] @ E[db_].T
                S = S[:, HAS[db_]]
                prof_fill[(fam, h, db_)] = float((S.sum(1) * w).sum() / (w.sum() * S.shape[1])) if S.size else 0.0
    log.info("Đã tính giá trị fill (%.0fs)", time.time() - t0)
    if a.dry_run:
        log.info("--dry-run: không ghi DB")
        return

    # ---------------------------------------------------------------- xuất bản
    version = f"{C.MODEL_VERSION_PREFIX}-{datetime.now():%Y%m%d-%H%M%S}"
    out = s.artifacts_dir / "hybrid" / version
    out.mkdir(parents=True, exist_ok=True)
    rk = None
    if a.ranker:
        rk = json.loads(Path(a.ranker).read_text(encoding="utf-8"))
        if not build or rk["scores_file"].replace("_scores.npz", ".pkl") != Path(a.from_build).name:
            raise SystemExit("--ranker phải học trên điểm của đúng lần build --from-build")
        if rk["model"]["type"] == "hgb":
            shutil.copy2(Path(a.ranker).with_suffix(".joblib"), out / rk["model"]["artifact"])
    if build:
        from scripts.publish_hybrid import train_production_cf
        cf_info = train_production_cf(build["X"], out)
        files = {p.name: sha256(p) for p in sorted(out.iterdir())}
    else:
        for name in src.artifact_sha256:
            shutil.copy2(src_dir / name, out / name)
        files = {p.name: sha256(p) for p in sorted(out.iterdir())}
        if any(files[nm] != h for nm, h in src.artifact_sha256.items()):
            raise SystemExit("Chép artifact CF lỗi (sha256 khác)")
    vocab = sorted(CV.vocabulary_.items(), key=lambda kv: kv[1])
    with SessionLocal() as db:
        cid = {c.course_key: c.id for c in db.scalars(select(M.Course))}
        rows = [{"course_id": cid[ck], "chunk_key": key, "content": CH[key][i], "n_chars": len(CH[key][i]),
                 "content_sha1": sha1(CH[key][i])} for i, ck in enumerate(keys) for key in C.COURSE_KEYS if CH[key][i]]
        for b0 in range(0, len(rows), 2000):
            st = insert(M.CourseChunk).values(rows[b0:b0 + 2000])
            db.execute(st.on_conflict_do_update(constraint="uq_course_chunk", set_={
                "content": st.excluded.content, "n_chars": st.excluded.n_chars, "content_sha1": st.excluded.content_sha1}))
        present = {(r["course_id"], r["chunk_key"]) for r in rows}
        ids = db.execute(select(M.CourseChunk.course_id, M.CourseChunk.chunk_key, M.CourseChunk.id)).all()
        stale = [chid for c_, key, chid in ids if (c_, key) not in present]
        if stale:
            db.execute(delete(M.CourseChunk).where(M.CourseChunk.id.in_(stale)))
        chunk_id = {(c_, key): chid for c_, key, chid in ids if (c_, key) in present}
        erows = [{"chunk_id": chunk_id[(cid[ck], key)], "model_id": em.id, "vector": E[key][i],
                  "content_sha1": sha1(CH[key][i])} for i, ck in enumerate(keys) for key in C.COURSE_KEYS if CH[key][i]]
        for b0 in range(0, len(erows), 1000):
            st = insert(M.CourseChunkEmbedding).values(erows[b0:b0 + 1000])
            db.execute(st.on_conflict_do_update(index_elements=["chunk_id", "model_id"], set_={
                "vector": st.excluded.vector, "content_sha1": st.excluded.content_sha1,
                "created_at": text("timezone('UTC', now())")}))
        cfg = dict(src.config)
        if build:
            cfg.update(build["config"])
            cfg["cf"] = {**cf_info, "n_items": n_cf}
        else:
            cfg["cf"] = {**cfg["cf"], "n_items": n_cf}
        cfg["profile_chunks"] = list(PCH)
        metrics = build["report"] if build else src.metrics
        cfg.pop("ranker", None)
        cfg.pop("mmr", None)
        if rk:
            cfg["ranker"] = rk["model"]
            cfg["ranker_selection"] = {"selected": rk["selected"], "params": rk["params"], "source": Path(a.ranker).name}
            if rk.get("mmr"):
                cfg["mmr"] = {"lambda": rk["mmr"]["selected_lambda"], "pool": rk["mmr"]["pool"]}
            t = rk["test"]["ranker"]
            metrics = json.loads(json.dumps(metrics))
            metrics["methods"]["hybrid_ltr"] = {
                "val_ndcg10": round(rk["selection_B"][rk["selected"]]["warm"], 4),
                **{f"test_{k_}": round(v, 4) for k_, v in t.items()},
                "by_group": {g: v["ranker"] for g, v in rk["test"]["by_group"].items()}}
            metrics.setdefault("paired", []).append({"a": "hybrid_ltr", "b": "hybrid", "diff": rk["test"]["delta_ndcg10"],
                                                     "ci95": rk["test"]["ci95"], "significant": rk["test"]["ci95"][0] > 0})
            metrics["ranker"] = {k_: rk[k_] for k_ in ("selected", "test", "test_cold", "mmr") if k_ in rk}
        if a.mmr is not None and not rk:
            from recsys.hybrid.ranker import MMR_POOL
            cfg["mmr"] = {"lambda": float(a.mmr), "pool": MMR_POOL}
        cfg["data_dir"] = str(s.data_dir)
        cfg["pair_fill"] = pair_fill
        cfg["catalog"] = {
            "n_items": n, "n_cf_items": n_cf, "extended_from": a.from_build or src.version,
            "extended_at": datetime.now().isoformat(),
            "method": ("extend_hybrid_catalog --from-build: k1/b, gộp, hệ số hồi quy học lại trên val của tập huấn luyện "
                       "(build_hybrid), BPR/NCF huấn luyện lại; tính lại" if build else
                       "extend_hybrid_catalog: giữ k1/b, gộp, hệ số hồi quy, BPR/NCF của phiên bản nguồn; tính lại")
                      + " chunk, BM25 (IDF trên catalog mới), vector e5, giá trị fill",
            "cf_cold_items": "BPR-MF / NCF không có vector cho khóa ngoài n_cf_items → điểm NaN → z = 0 (trung lập); "
                             "ItemKNN / độ phổ biến tính trực tuyến từ bảng interactions",
            "metrics_note": f"metrics của lần huấn luyện / phiên bản nguồn – đo trên {n_cf} khóa có lượt học, chưa đo lại trên "
                            f"catalog {n} khóa vì các khóa mở rộng chưa có lượt học",
            "vocab_size_source": src.vocab_size,
        }
        mv = M.RecModelVersion(version=version, method=src.method, embedding_model_id=em.id, bm25_k1=k1,
                               bm25_b=b, vocab_size=V, tokenizer=src.tokenizer, config=cfg,
                               metrics=metrics,
                               artifact_dir=str(out.relative_to(s.artifacts_dir)), artifact_sha256=files, is_active=False)
        db.add(mv)
        db.flush()
        for b0 in range(0, V, 5000):
            db.execute(insert(M.LexicalTerm), [{"model_version_id": mv.id, "term_id": int(j), "term": t[:200]}
                                               for t, j in vocab[b0:b0 + 5000]])
        lrows = []
        for key in C.COURSE_KEYS:
            Dk = D[key]
            dl = np.asarray(C_CH[key].sum(1)).ravel()
            for i, ck in enumerate(keys):
                if not CH[key][i]:
                    continue
                r = Dk.getrow(i)
                lrows.append({"chunk_id": chunk_id[(cid[ck], key)], "model_version_id": mv.id,
                              "weights": SparseVector({int(j): float(v) for j, v in zip(r.indices, r.data)}, V),
                              "n_terms": int(r.nnz), "doc_len": float(dl[i])})
        for b0 in range(0, len(lrows), 2000):
            db.execute(insert(M.CourseChunkLexical), lrows[b0:b0 + 2000])
        frows = []
        for f in feats_src:
            fill_v = prof_fill.get((f["family"], f["query_chunk"], f["doc_chunk"])) if f["query_side"] == "profile" else None
            frows.append({"model_version_id": mv.id, **f, "fill_value": fill_v})
        db.execute(insert(M.FusionWeight), frows)
        db.execute(update(M.RecModelVersion).where(M.RecModelVersion.id != mv.id).values(is_active=False))
        db.flush()
        mv.is_active = True
        db.commit()
        from scripts.migrate_hybrid import ensure_ann_index
        with db.bind.begin() as c:
            ensure_ann_index(c, em.id, em.dim)
    (out / "manifest.json").write_text(json.dumps({"version": version, "files": files, "catalog": cfg["catalog"]},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    if cache.exists():
        cache.unlink()
    log.info("Xuất bản %s: %d chunk, %d vector, %d thuật ngữ, %d hệ số (%.1f phút)", version, len(rows), len(erows), V,
             len(frows), (time.time() - t0) / 60)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
