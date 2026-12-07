"""Phía ứng dụng của mô hình lai: nạp phiên bản đang hoạt động từ PostgreSQL, CF trực tuyến, chunk hồ sơ người học.

- Vector / trọng số BM25 / hệ số hồi quy đọc từ DB (rec_model_versions.is_active); BPR / NCF đọc từ artifacts (kiểm sha256).
- ItemKNN, độ phổ biến tính từ bảng interactions (chỉ lượt "đã học") – tự tính lại khi có lượt học mới.
- Chunk hồ sơ (ngành, mục tiêu nghề, sở thích, mô tả nghề O*NET) lưu ở learner_profile_chunks; vector e5 lưu ở
  learner_profile_chunk_embeddings, chỉ mã hóa lại khi văn bản đổi (so content_sha1).
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time

import numpy as np
import pandas as pd
import scipy.sparse as sp
import torch
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ServiceUnavailable
from app.db import models as M
from recsys.text import split_list
from recsys.hybrid import cf as CF
from recsys.hybrid import config as C
from recsys.hybrid.core import profile_chunks
from recsys.hybrid.encoder import SemanticEncoderUnavailable, semantic_encoder
from recsys.hybrid.engine import CourseMeta, HybridBundle, HybridContext, HybridEngine

log = logging.getLogger(__name__)


class HybridUnavailable(RuntimeError):
    pass


def _sha1(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


def _sha256(p) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ====================================================================== nạp mô hình
def active_version(db: Session) -> M.RecModelVersion:
    mv = db.scalar(select(M.RecModelVersion).where(M.RecModelVersion.is_active))
    if mv is None:
        raise HybridUnavailable("Chưa có mô hình lai đang hoạt động. Chạy: python -m scripts.migrate_hybrid apply && "
                                "python -m scripts.build_hybrid")
    return mv


def load_bundle(db: Session) -> HybridBundle:
    mv = active_version(db)
    em = db.get(M.EmbeddingModel, mv.embedding_model_id)
    courses = db.execute(select(M.Course.id, M.Course.course_key, M.Course.vector_index).order_by(M.Course.vector_index)).all()
    n = len(courses)
    if [vi for _, _, vi in courses] != list(range(n)):
        raise HybridUnavailable("vector_index của courses không liên tục 0..n-1")
    pos = {cid: vi for cid, _, vi in courses}
    V = mv.vocab_size
    text = {k: [""] * n for k in C.COURSE_KEYS}
    HAS = {k: np.zeros(n, bool) for k in C.COURSE_KEYS}
    E = {k: np.zeros((n, em.dim), np.float32) for k in C.COURSE_KEYS}
    rows = db.execute(select(M.CourseChunk.id, M.CourseChunk.course_id, M.CourseChunk.chunk_key, M.CourseChunk.content,
                             M.CourseChunk.content_sha1, M.CourseChunkEmbedding.vector, M.CourseChunkEmbedding.content_sha1)
                      .outerjoin(M.CourseChunkEmbedding, (M.CourseChunkEmbedding.chunk_id == M.CourseChunk.id)
                                 & (M.CourseChunkEmbedding.model_id == em.id))).all()
    stale = 0
    for _, cid, key, content, sha, vec, vsha in rows:
        i = pos[cid]
        text[key][i], HAS[key][i] = content, True
        if vec is None or vsha != sha:
            stale += 1
            continue
        E[key][i] = np.asarray(vec, np.float32)
    if stale:
        raise HybridUnavailable(f"{stale} chunk khóa học chưa có vector {em.name} hoặc vector đã cũ – chạy lại build_hybrid")
    D = {k: sp.lil_matrix((n, V), dtype=np.float32) for k in C.COURSE_KEYS}
    for cid, key, w in db.execute(select(M.CourseChunk.course_id, M.CourseChunk.chunk_key, M.CourseChunkLexical.weights)
                                  .join(M.CourseChunkLexical, M.CourseChunkLexical.chunk_id == M.CourseChunk.id)
                                  .where(M.CourseChunkLexical.model_version_id == mv.id)):
        coo = w.to_coo()
        D[key][pos[cid], coo.col] = coo.data.astype(np.float32)
    D = {k: v.tocsr() for k, v in D.items()}
    vocab = [t for (t,) in db.execute(select(M.LexicalTerm.term).where(M.LexicalTerm.model_version_id == mv.id)
                                     .order_by(M.LexicalTerm.term_id))]
    if len(vocab) != V:
        raise HybridUnavailable(f"Từ điển có {len(vocab)} thuật ngữ, phiên bản yêu cầu {V}")
    feats = {"lexical": [], "semantic": []}
    for f in db.scalars(select(M.FusionWeight).where(M.FusionWeight.model_version_id == mv.id).order_by(M.FusionWeight.position)):
        feats[f.family].append({"side": f.query_side, "q": f.query_chunk, "d": f.doc_chunk, "agg": f.aggregation,
                                "coef": f.coef, "fill": f.fill_value})
    # CF học máy (artifacts, kiểm tra sha256)
    adir = get_settings().artifacts_dir / mv.artifact_dir
    for name, h in mv.artifact_sha256.items():
        p = adir / name
        if not p.exists() or _sha256(p) != h:
            raise HybridUnavailable(f"Artifact {p} thiếu hoặc không khớp sha256")
    users = {int(k): v for k, v in json.loads((adir / "cf_users.json").read_text()).items()}
    cfi = mv.config["cf"]
    bpr = CF.BPR(len(users), n, cfi["bpr"]["f"])
    bpr.load_state_dict(torch.load(adir / "bpr.pt", map_location="cpu", weights_only=True))
    ncf = CF.NeuMF(len(users), n, cfi["ncf"]["f"])
    ncf.load_state_dict(torch.load(adir / "ncf.pt", map_location="cpu", weights_only=True))
    return HybridBundle(version=mv.version, method=mv.method, metrics=mv.metrics, config=mv.config,
                        course_ids=[k for _, k, _ in courses], chunk_text=text, HAS=HAS, E=E, D=D, vocab=vocab,
                        k1=mv.bm25_k1, b=mv.bm25_b, features=feats, bpr=bpr.eval(), ncf=ncf.eval(), cf_users=users,
                        tokenizer=mv.tokenizer, embedding_model=em.name)


def cf_matrices(db: Session, n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """ItemKNN S, phổ biến, số người học chung – từ mọi lượt 'đã học' hiện có (không chỉ dữ liệu gốc).

    Đọc thẳng số nguyên qua driver: nhanh hơn nhiều so với dựng ORM Row.
    """
    rows = db.connection().exec_driver_sql(
        "SELECT i.user_id, c.vector_index "
        "FROM interactions i JOIN courses c ON c.id = i.course_id WHERE i.status = ANY(%(s)s)",
        {"s": list(M.LEARNED_STATUSES)}).fetchall()
    a = np.array([tuple(r) for r in rows], dtype=np.int64).reshape(-1, 2)   # np.array(Row) chậm ~40 lần
    h = pd.DataFrame({"i": a[:, 1]})
    h["u"] = np.unique(a[:, 0], return_inverse=True)[1] if len(a) else np.zeros(0, np.int64)
    nu = int(h.u.max()) + 1 if len(h) else 1
    return CF.itemknn_pop(h, nu, n)


def interactions_stamp(db: Session) -> tuple:
    return tuple(db.execute(select(func.count(), func.max(M.Interaction.updated_at), func.max(M.Interaction.id))
                            .where(M.Interaction.status.in_(M.LEARNED_STATUSES))).one())


def catalog(db: Session) -> list[CourseMeta]:
    return [CourseMeta(idx=c.vector_index, course_id=c.course_key, title=c.title, skills=split_list(c.skills_text),
                       required=split_list(c.required_skills_text), domains=split_list(c.domain),
                       subdomains=split_list(c.subdomain), series=c.series, series_order=c.series_order,
                       prereq_source=c.prerequisite_source, level=c.level, learners=c.learners_in_data)
            for c in db.scalars(select(M.Course))]


class HybridRuntime:
    """Một engine lai dùng chung trong tiến trình; tự nạp lại khi đổi phiên bản hoặc có lượt học mới (CF trực tuyến)."""

    def __init__(self):
        self._engine: HybridEngine | None = None
        self._stamp: tuple | None = None
        self._lock = threading.Lock()
        self.error: str | None = None
        self.loaded_at: float | None = None

    def engine(self, db: Session) -> HybridEngine:
        mv_ver = db.scalar(select(M.RecModelVersion.version).where(M.RecModelVersion.is_active))
        stamp = interactions_stamp(db)
        with self._lock:
            try:
                if self._engine is None or self._engine.B.version != mv_ver:
                    t = time.time()
                    B = load_bundle(db)
                    self._engine = HybridEngine(B, catalog(db), *cf_matrices(db, B.n_items))
                    self._stamp, self.loaded_at, self.error = stamp, time.time(), None
                    log.info("Nạp mô hình lai %s trong %.1fs", B.version, time.time() - t)
                elif stamp != self._stamp:
                    e = self._engine
                    e.set_cf(*cf_matrices(db, e.n))
                    self._stamp = stamp
            except HybridUnavailable as ex:
                self.error = str(ex)
                raise ServiceUnavailable(f"Mô hình lai chưa sẵn sàng: {ex}", "engine_unavailable") from ex
        return self._engine

    def reset(self) -> None:
        with self._lock:
            self._engine = None


hybrid_runtime = HybridRuntime()


# ====================================================================== chunk hồ sơ người học
def profile_chunk_texts(db: Session, p: M.LearnerProfile | None) -> tuple[dict[str, str], dict[str, str]]:
    """→ ({chunk: văn bản}, {chunk: nguồn}). Mô tả nghề lấy theo mã O*NET đã chọn (bảng onet_occupations)."""
    if p is None:
        return {}, {}
    desc = None
    if p.career_onet_code:
        desc = db.scalar(select(M.OnetOccupation.description).where(M.OnetOccupation.code == p.career_onet_code))
    elif p.career_goal:
        desc = db.scalar(select(M.OnetOccupation.description).where(M.OnetOccupation.title == p.career_goal))
    ch = profile_chunks(p.field_of_study, p.career_goal, p.interests, desc)
    src = {"field": "learner_profiles.field_of_study", "career": "learner_profiles.career_goal",
           "interests": "learner_profiles.interests", "career_desc": "onet_occupations.description"}
    return {k: v for k, v in ch.items() if v}, src


def sync_profile_chunks(db: Session, user_id: int, encode: bool = True) -> tuple[dict[str, str], dict[str, np.ndarray]]:
    """Đồng bộ chunk hồ sơ + vector e5 (chỉ mã hóa chunk mới / đã đổi). Trả (chunk, vector)."""
    p = db.get(M.LearnerProfile, user_id)
    texts, src = profile_chunk_texts(db, p)
    cur = {c.chunk_key: c for c in db.scalars(select(M.LearnerProfileChunk).where(M.LearnerProfileChunk.user_id == user_id))}
    for key in set(cur) - set(texts):
        db.delete(cur[key])
    for key, t in texts.items():
        sha = _sha1(t)
        if key not in cur or cur[key].content_sha1 != sha:
            db.execute(insert(M.LearnerProfileChunk).values(user_id=user_id, chunk_key=key, content=t, content_sha1=sha,
                                                            source=src[key])
                       .on_conflict_do_update(index_elements=["user_id", "chunk_key"],
                                              set_={"content": t, "content_sha1": sha, "source": src[key],
                                                    "updated_at": func.timezone("UTC", func.now())}))
    db.flush()
    vecs: dict[str, np.ndarray] = {}
    em = db.scalar(select(M.EmbeddingModel).where(M.EmbeddingModel.name == C.SEM_MODEL))
    if em is None or not texts:
        db.commit()
        return texts, vecs
    have = {r.chunk_key: r for r in db.scalars(select(M.LearnerProfileChunkEmbedding).where(
        M.LearnerProfileChunkEmbedding.user_id == user_id, M.LearnerProfileChunkEmbedding.model_id == em.id))}
    todo = [k for k, t in texts.items() if k not in have or have[k].content_sha1 != _sha1(t)]
    for k in texts:
        if k not in todo:
            vecs[k] = np.asarray(have[k].vector, np.float32)
    if todo and encode:
        try:
            V = semantic_encoder.encode([texts[k] for k in todo])
        except SemanticEncoderUnavailable as e:
            db.commit()
            raise ServiceUnavailable(f"Mô hình {C.SEM_MODEL} không tải được: {e}", "model_unavailable") from e
        for k, v in zip(todo, V):
            db.execute(insert(M.LearnerProfileChunkEmbedding).values(user_id=user_id, chunk_key=k, model_id=em.id, vector=v,
                                                                     content_sha1=_sha1(texts[k]))
                       .on_conflict_do_update(index_elements=["user_id", "chunk_key", "model_id"],
                                              set_={"vector": v, "content_sha1": _sha1(texts[k]),
                                                    "created_at": func.timezone("UTC", func.now())}))
            vecs[k] = v
    db.commit()
    return texts, vecs


def build_context(db: Session, user: M.User) -> HybridContext:
    from app.services.profile_service import get_or_create, history, knowledge_skills
    p = get_or_create(db, user)
    texts, vecs = sync_profile_chunks(db, user.id)
    known = [s["name"] for s in knowledge_skills(db, user.id)["skills"]]
    return HybridContext(history=history(db, user.id), profile_chunks=texts, profile_vecs=vecs,
                         dataset_user_id=user.dataset_user_id if user.is_dataset_user else None,
                         interests=split_list(p.interests), current_skills=known, career_goal=p.career_goal,
                         cache_key=f"u{user.id}")


def clear_profile_chunks(db: Session, user_id: int) -> None:
    db.execute(delete(M.LearnerProfileChunk).where(M.LearnerProfileChunk.user_id == user_id))
    db.commit()
