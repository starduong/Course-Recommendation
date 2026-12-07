"""Xuất bản mô hình lai đã huấn luyện (gọi từ scripts/build_hybrid.py): artifacts CF + toàn bộ vector vào PostgreSQL.

Một giao dịch DB duy nhất: chunk khóa học, vector e5 (dense), trọng số BM25 (sparsevec) + từ điển, hệ số hồi quy logistic,
phiên bản mô hình (kèm kết quả val/test) → kích hoạt phiên bản mới, tắt phiên bản cũ. Lỗi ở bất kỳ bước nào → không đổi gì.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from pgvector import SparseVector
from sqlalchemy import delete, select, text, update
from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.db import models as M
from app.db.session import SessionLocal
from recsys.hybrid import cf as CF
from recsys.hybrid import config as C

log = logging.getLogger("publish_hybrid")


def sha1(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def train_production_cf(X, out: Path) -> dict:
    """BPR-MF / NCF với cấu hình đã chọn trên val, huấn luyện lại trên TOÀN BỘ lượt học (train + val + test)."""
    allh = pd.concat([X.tr, X.va, X.te])[["userId", "courseId"]].drop_duplicates()
    users = np.sort(allh.userId.unique())
    umap = {int(u): j for j, u in enumerate(users)}
    cmap = {c: j for j, c in enumerate(X.k.courseId)}
    pu = allh.userId.map(umap).values
    pi = allh.courseId.map(cmap).values
    info = {"users": len(users), "interactions": int(len(allh))}
    for kind in ("bpr", "ncf"):
        b = X.cf_choice[kind]["best"]
        m = CF.train_cf(kind, pu, pi, len(users), X.NI, b["f"], b["wd"], b["epochs"])[0]
        torch.save(m.state_dict(), out / f"{kind}.pt")
        info[kind] = {"f": b["f"], "wd": b["wd"], "epochs": b["epochs"], "val_ndcg10_selection": round(b["val"], 4)}
        log.info("Huấn luyện %s cho phục vụ: f=%s wd=%s epochs=%s", kind, b["f"], b["wd"], b["epochs"])
    (out / "cf_users.json").write_text(json.dumps(umap), encoding="utf-8")
    return info


def publish_model(X, report: dict, data_dir: Path) -> str:
    s = get_settings()
    version = f"{C.MODEL_VERSION_PREFIX}-{datetime.now():%Y%m%d-%H%M%S}"
    out = s.artifacts_dir / "hybrid" / version
    out.mkdir(parents=True, exist_ok=True)
    cf_info = train_production_cf(X, out)
    files = {p.name: sha256(p) for p in sorted(out.iterdir())}
    CV, D = X.lex["CV"], X.lex["D"]
    vocab = sorted(CV.vocabulary_.items(), key=lambda kv: kv[1])
    V = len(vocab)

    with SessionLocal() as db:
        courses = {c.course_key: c for c in db.scalars(select(M.Course))}
        keys = list(X.k.courseId)
        missing = [k for k in keys if k not in courses]
        if missing:
            raise RuntimeError(f"{len(missing)} khóa trong dữ liệu chưa có trong DB (vd. {missing[:3]}) – chạy import_data")
        bad = [k for i, k in enumerate(keys) if courses[k].vector_index != i]
        if bad:
            raise RuntimeError(f"Thứ tự khóa (vector_index) lệch với khoa_hoc.csv: {bad[:3]}")

        # 1) mô hình mã hóa
        em = db.scalar(select(M.EmbeddingModel).where(M.EmbeddingModel.name == C.SEM_MODEL))
        if em is None:
            em = M.EmbeddingModel(name=C.SEM_MODEL, dim=C.SEM_DIM, text_prefix=C.SEM_PREFIX, max_tokens=C.SEM_MAX_LEN,
                                  normalized=True)
            db.add(em)
            db.flush()

        # 2) chunk khóa học (upsert theo (course_id, chunk_key); xóa chunk nay đã rỗng)
        rows = []
        for i, ck in enumerate(keys):
            for key in C.COURSE_KEYS:
                t = X.CH[key][i]
                if t:
                    rows.append({"course_id": courses[ck].id, "chunk_key": key, "content": t, "n_chars": len(t),
                                 "content_sha1": sha1(t)})
        st = insert(M.CourseChunk).values(rows)
        db.execute(st.on_conflict_do_update(constraint="uq_course_chunk", set_={
            "content": st.excluded.content, "n_chars": st.excluded.n_chars, "content_sha1": st.excluded.content_sha1}))
        present = {(r["course_id"], r["chunk_key"]) for r in rows}
        for cid_, key, chid in db.execute(select(M.CourseChunk.course_id, M.CourseChunk.chunk_key, M.CourseChunk.id)).all():
            if (cid_, key) not in present:
                db.execute(delete(M.CourseChunk).where(M.CourseChunk.id == chid))
        chunk_id = {(cid_, key): chid for cid_, key, chid in
                    db.execute(select(M.CourseChunk.course_id, M.CourseChunk.chunk_key, M.CourseChunk.id)).all()}

        # 3) vector dense e5 của chunk
        E = X.sem["E"]
        erows = [{"chunk_id": chunk_id[(courses[ck].id, key)], "model_id": em.id, "vector": E[key][i],
                  "content_sha1": sha1(X.CH[key][i])}
                 for i, ck in enumerate(keys) for key in C.COURSE_KEYS if X.CH[key][i]]
        st = insert(M.CourseChunkEmbedding).values(erows)
        db.execute(st.on_conflict_do_update(index_elements=["chunk_id", "model_id"], set_={
            "vector": st.excluded.vector, "content_sha1": st.excluded.content_sha1, "created_at": text("timezone('UTC', now())")}))

        # 4) phiên bản mô hình
        feats = {"lexical": X.lexical_features, "semantic": X.semantic_features}
        mv = M.RecModelVersion(
            version=version, method=C.MODES["hybrid"]["notebook_name"], embedding_model_id=em.id,
            bm25_k1=float(X.lex["k1"]), bm25_b=float(X.lex["b"]), vocab_size=V,
            tokenizer={k: (list(v) if isinstance(v, tuple) else v) for k, v in C.TOK_CH.items()},
            config={"source_notebook": C.NOTEBOOK_SOURCE, "data_dir": str(data_dir), "components": list(C.COMPONENTS),
                    "fusion": "CombSUM (z-score, trọng số bằng nhau)", "semantic_model": C.SEM_MODEL,
                    "course_chunks": list(C.COURSE_KEYS), "profile_chunks": X.PKEYS, "cf": cf_info,
                    "cf_grid": {k: v["grid"] for k, v in X.cf_choice.items()},
                    "val_users": len(X.US["val"]), "test_users": len(X.US["test"]),
                    "lr": {"negatives": C.LR_NEG, "C": C.LR_C}},
            metrics=report, artifact_dir=str(out.relative_to(s.artifacts_dir)), artifact_sha256=files, is_active=False)
        db.add(mv)
        db.flush()

        # 5) từ điển + trọng số BM25 (sparsevec)
        for a in range(0, V, 5000):
            db.execute(insert(M.LexicalTerm), [{"model_version_id": mv.id, "term_id": int(j), "term": t[:200]}
                                               for t, j in vocab[a:a + 5000]])
        lrows = []
        for key in C.COURSE_KEYS:
            Dk = D[key].tocsr()
            dl = np.asarray(X.lex["C_CH"][key].sum(1)).ravel()
            for i, ck in enumerate(keys):
                if not X.CH[key][i]:
                    continue
                r = Dk.getrow(i)
                lrows.append({"chunk_id": chunk_id[(courses[ck].id, key)], "model_version_id": mv.id,
                              "weights": SparseVector({int(j): float(v) for j, v in zip(r.indices, r.data)}, V),
                              "n_terms": int(r.nnz), "doc_len": float(dl[i])})
        db.execute(insert(M.CourseChunkLexical), lrows)

        # 6) hệ số hồi quy logistic (36 ô + ô hồ sơ) của từ vựng / ngữ nghĩa
        frows = []
        for fam, fs in feats.items():
            for pos, f in enumerate(fs):
                frows.append({"model_version_id": mv.id, "family": fam, "query_side": f["side"], "query_chunk": f["q"],
                              "doc_chunk": f["d"], "position": pos, "aggregation": f["agg"], "coef": f["coef"],
                              "fill_value": f.get("fill")})
        db.execute(insert(M.FusionWeight), frows)

        # 7) kích hoạt
        db.execute(update(M.RecModelVersion).where(M.RecModelVersion.id != mv.id).values(is_active=False))
        db.flush()
        mv.is_active = True
        db.commit()
        from scripts.migrate_hybrid import ensure_ann_index
        with db.bind.begin() as c:
            ensure_ann_index(c, em.id, em.dim)
    (out / "manifest.json").write_text(json.dumps({"version": version, "files": files, "metrics": report,
                                                   "cf": cf_info}, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("Xuất bản %s: %d chunk, %d vector, %d thuật ngữ, %d hệ số", version, len(rows), len(erows), V, len(frows))
    return version
