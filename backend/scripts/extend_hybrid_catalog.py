"""Xuất bản một lần build_hybrid (học trên 278 khóa của notebook) lên catalog đang phục vụ (4.114 khóa) → kích hoạt.

    python -m scripts.extend_hybrid_catalog --from-build logs/hybrid_eval_<ts>.pkl [--dry-run]

GIỮ NGUYÊN từ lần build (chọn trên val của data_Final_can_bang): k1/b của BM25, cách gộp tổng/max từng ô, 2 mô hình
XGBoost ghép 54 ô (từ vựng, ngữ nghĩa), μ và β của công thức λ.
TÍNH LẠI TRÊN CATALOG (cùng công thức, không tham số mới):
  - chunk 6 trường cho mọi khóa (course_chunks);
  - BM25: CountVectorizer(TOK_CH) fit trên mọi chunk khóa + văn bản hồ sơ → IDF / độ dài TB trên catalog;
  - BGE-M3: vector dense của chunk (bộ đệm artifacts/cache/bge_m3_chunks.npz – scripts/encode_bge_m3_chunks);
  - giá trị fill của ô lịch sử (trung bình toàn ma trận, như `fill`) → config["pair_fill"].
  Ô hồ sơ dùng trung_tinh (trung bình theo hàng lúc phục vụ) nên không cần giá trị lưu sẵn.
CHÉP từ phiên bản đang hoạt động: mô hình NCF phục vụ chế độ CF (bản Kaggle 4.114 khóa – ncf.pt, cf_users.json, …),
  kết quả CF 4.114 khóa (metrics["cf_4114"]).
Markov không có tham số lưu: đếm trực tuyến từ bảng interactions lúc phục vụ.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import pickle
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
CF_FILES = ("ncf.pt", "cf_users.json", "kaggle_manifest.json")


def sha1(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-build", required=True, help="logs/hybrid_eval_<ts>.pkl của build_hybrid (kèm .json, _xgb_*.json)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    s = get_settings()
    t0 = time.time()
    bp = Path(a.from_build).resolve()
    B = pickle.load(open(bp, "rb"))
    report = json.loads(bp.with_suffix(".json").read_text(encoding="utf-8"))
    k = pd.read_csv(Path(s.data_dir) / "khoa_hoc.csv", dtype={"courseId": str}, low_memory=False)
    keys = k.courseId.tolist()
    n, n_build = len(keys), len(B["course_ids"])
    if keys[:n_build] != B["course_ids"]:
        raise SystemExit("Các khóa của lần build không phải các khóa đầu catalog (vector_index) – dừng")

    with SessionLocal() as db:
        src = db.scalar(select(M.RecModelVersion).where(M.RecModelVersion.is_active))
        if src is None:
            raise SystemExit("Chưa có phiên bản đang hoạt động để chép mô hình NCF (chạy publish_cf_kaggle trước)")
        courses = {c.course_key: c for c in db.scalars(select(M.Course))}
        if len(courses) != n or any(courses.get(c) is None or courses[c].vector_index != i for i, c in enumerate(keys)):
            raise SystemExit("courses trong DB khác khoa_hoc.csv (thứ tự vector_index)")
        from app.services.hybrid_service import dataset_profile_chunks
        profiles = dataset_profile_chunks(db)
    src_dir = s.artifacts_dir / src.artifact_dir
    missing = [f for f in CF_FILES if not (src_dir / f).exists()]
    if missing:
        raise SystemExit(f"Phiên bản {src.version} thiếu {missing} – cần mô hình NCF Kaggle")
    log.info("Build %s (%d khóa, k1=%s b=%s, μ=%s β=%s λmax=%s) → catalog %d khóa; NCF chép từ %s", bp.name,
             n_build, B["lex"]["k1"], B["lex"]["b"], B["mu"], B["beta"], B.get("lmax"), n, src.version)
    lmax = float(B.get("lmax") or 1.0)

    # ---------------------------------------------------------------- chunk
    ch = [course_chunks(r.ten, r.ky_nang_dat_duoc, r.muc_tieu_hoc_tap, r.yeu_cau_dau_vao, r.mo_ta, r.noi_dung)
          for r in k.itertuples()]
    CH = {key: [c[key] for c in ch] for key in C.COURSE_KEYS}
    HAS = {key: np.array([bool(t) for t in v]) for key, v in CH.items()}
    UNIQ = sorted({t for p in profiles.values() for t in p.values() if t})

    # ---------------------------------------------------------------- BM25
    k1, b = float(B["lex"]["k1"]), float(B["lex"]["b"])
    CV = CountVectorizer(dtype=np.float32, **C.TOK_CH).fit([t for f in C.COURSE_KEYS for t in CH[f] if t] + UNIQ)
    C_CH = {f: CV.transform(CH[f]).tocsr() for f in C.COURSE_KEYS}
    D = {f: bm25_D(C_CH[f], k1, b) for f in C.COURSE_KEYS}
    Q = {f: binq(C_CH[f]) for f in C.COURSE_KEYS}
    V = len(CV.vocabulary_)
    log.info("BM25: %d thuật ngữ", V)

    # ---------------------------------------------------------------- BGE-M3
    from recsys.hybrid.encoder import semantic_encoder
    texts = [t for f in C.COURSE_KEYS for t in CH[f] if t]
    todo = [t for t in dict.fromkeys(texts) if sha1(t) not in semantic_encoder.cache()]
    log.info("BGE-M3: %d chunk, %d chưa có trong bộ đệm", len(texts), len(todo))
    for a0 in range(0, len(todo), 256):
        semantic_encoder.encode(todo[a0:a0 + 256])
        semantic_encoder.save_cache()
    E = {f: semantic_encoder.encode(CH[f]) for f in C.COURSE_KEYS}

    # ---------------------------------------------------------------- giá trị fill của ô lịch sử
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
    log.info("Đã tính giá trị fill (%.0fs)", time.time() - t0)
    if a.dry_run:
        log.info("--dry-run: không ghi DB")
        return

    # ---------------------------------------------------------------- artifacts
    version = f"{C.MODEL_VERSION_PREFIX}-{datetime.now():%Y%m%d-%H%M%S}"
    out = s.artifacts_dir / "hybrid" / version
    out.mkdir(parents=True, exist_ok=False)
    for f in CF_FILES:
        shutil.copy2(src_dir / f, out / f)
    content_cfg = {}
    for fam, F in B["content"].items():
        shutil.copy2(bp.parent / F["model_file"], out / f"xgb_{fam}.json")
        content_cfg[fam] = {"model_file": f"xgb_{fam}.json", "best_iteration": int(F["best_iteration"]),
                            "n_features": len(F["features"]), "params": "content.XGB_PARAMS (ô 2 notebook)"}
    files = {p.name: sha256(p) for p in sorted(out.iterdir())}
    from recsys.hybrid.content import ContentModel
    imp = {fam: ContentModel(out / c["model_file"], c["best_iteration"], c["n_features"]).importance()
           for fam, c in content_cfg.items()}

    vocab = sorted(CV.vocabulary_.items(), key=lambda kv: kv[1])
    with SessionLocal() as db:
        em = db.scalar(select(M.EmbeddingModel).where(M.EmbeddingModel.name == C.SEM_MODEL))
        if em is None:
            em = M.EmbeddingModel(name=C.SEM_MODEL, dim=C.SEM_DIM, text_prefix=C.SEM_PREFIX, max_tokens=C.SEM_MAX_LEN,
                                  normalized=True)
            db.add(em)
            db.flush()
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
        metrics = json.loads(json.dumps(report))
        # Catalog nhỏ hơn số khóa của mô hình NCF (vd. bản 278 khóa, nhánh catalog-278): NCF (Kaggle, 4.114 khóa) không
        # áp được – bỏ cấu hình CF và kết quả CF 4.114 khóa. Công thức λ không dùng NCF nên gợi ý không đổi.
        src_cf = src.config.get("cf") or {}
        cf_fits = int(src_cf.get("n_items") or n) <= n
        if cf_fits and (src.metrics or {}).get("cf_4114"):
            metrics["cf_4114"] = src.metrics["cf_4114"]
        cfg = {
            "method": "lambda", "source_notebook": C.NOTEBOOK_SOURCE, "data_dir": str(s.data_dir),
            "trained_on": B["data_dir"], "trained_from": bp.name,
            "components": list(C.HYBRID_COMPONENTS),
            "formula": {"mu": float(B["mu"]), "beta": float(B["beta"]), "lambda_max": lmax, "fixed_baseline": B["fixed"],
                        "text": "λ_u·Markov + (1−λ_u)·[β·BGE-M3 + (1−β)·BM25], λ_u = λmax·n_u/(n_u+μ)"},
            "content": content_cfg, "semantic_model": C.SEM_MODEL,
            "markov": {"source": "interactions (LEARNED_STATUSES), đếm trực tuyến lúc phục vụ"},
            "course_chunks": list(C.COURSE_KEYS), "profile_chunks": list(B["PKEYS"]),
            "cf": src.config.get("cf") if cf_fits else None, "cf_source_version": src.version,
            "ncf_reference": B.get("ncf_choice"),
            "pair_fill": pair_fill,
            "catalog": {"n_items": n, "n_cf_items": int(src_cf.get("n_items") or n) if cf_fits else 0,
                        "n_trained_items": n_build, "extended_at": datetime.now().isoformat(),
                        "metrics_note": f"metrics đo theo giao thức notebook trên {n_build} khóa (data_Final_can_bang); "
                                        f"phục vụ trên catalog {n} khóa"},
        }
        mv = M.RecModelVersion(version=version, method=C.MODES["hybrid"]["notebook_name"], embedding_model_id=em.id,
                               bm25_k1=k1, bm25_b=b, vocab_size=V,
                               tokenizer={kk: (list(v) if isinstance(v, tuple) else v) for kk, v in C.TOK_CH.items()},
                               config=cfg, metrics=metrics, artifact_dir=str(out.relative_to(s.artifacts_dir)),
                               artifact_sha256=files, is_active=False)
        db.add(mv)
        db.flush()
        for b0 in range(0, V, 5000):
            db.execute(insert(M.LexicalTerm), [{"model_version_id": mv.id, "term_id": int(j), "term": t[:200]}
                                               for t, j in vocab[b0:b0 + 5000]])
        lrows = []
        for key in C.COURSE_KEYS:
            dl = np.asarray(C_CH[key].sum(1)).ravel()
            for i, ck in enumerate(keys):
                if not CH[key][i]:
                    continue
                r = D[key].getrow(i)
                lrows.append({"chunk_id": chunk_id[(cid[ck], key)], "model_version_id": mv.id,
                              "weights": SparseVector({int(j): float(v) for j, v in zip(r.indices, r.data)}, V),
                              "n_terms": int(r.nnz), "doc_len": float(dl[i])})
        for b0 in range(0, len(lrows), 2000):
            db.execute(insert(M.CourseChunkLexical), lrows[b0:b0 + 2000])
        frows = []
        for fam, F in B["content"].items():
            g = imp[fam]
            tot = sum(g.values()) or 1.0
            for pos, f in enumerate(F["features"]):
                frows.append({"model_version_id": mv.id, "family": fam, "query_side": f["side"], "query_chunk": f["q"],
                              "doc_chunk": f["d"], "position": pos, "aggregation": f["agg"],
                              "coef": float(g.get(f"f{pos}", 0.0) / tot), "fill_value": None})
        db.execute(insert(M.FusionWeight), frows)
        db.execute(update(M.RecModelVersion).where(M.RecModelVersion.id != mv.id).values(is_active=False))
        db.flush()
        mv.is_active = True
        db.commit()
    (out / "manifest.json").write_text(json.dumps({"version": version, "files": files, "formula": cfg["formula"],
                                                   "catalog": cfg["catalog"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("Xuất bản + kích hoạt %s: %d chunk, %d vector, %d thuật ngữ, %d ô (%.1f phút). Quay lại: kích hoạt %s",
             version, len(rows), len(erows), V, len(frows), (time.time() - t0) / 60, src.version)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
