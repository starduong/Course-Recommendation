"""Phía ứng dụng của mô hình lai (công thức λ · Markov + BGE-M3 + BM25): nạp phiên bản đang hoạt động từ PostgreSQL,
Markov / độ phổ biến trực tuyến, chunk hồ sơ người học.

- Vector BGE-M3 / trọng số BM25 / thứ tự 54 ô đọc từ DB (rec_model_versions.is_active); XGBoost (xgb_*.json) và NCF
  (ncf.pt, chế độ CF) đọc từ artifacts (kiểm sha256).
- Markov: ma trận lượt chuyển đếm từ bảng interactions (chỉ lượt "đã học") – dựng lại khi có lượt học mới; độ phổ biến
  (phá hòa điểm) cũng vậy.
- Chunk hồ sơ (ngành, sở thích, mục tiêu nghề = MÔ TẢ nghề O*NET) lưu ở learner_profile_chunks; vector BGE-M3 lưu ở
  learner_profile_chunk_embeddings, chỉ mã hóa lại khi văn bản đổi (so content_sha1).
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time

import numpy as np
import scipy.sparse as sp
import torch
from sqlalchemy import func, select
from sqlalchemy import text as sql_text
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
from recsys.hybrid.markov import MarkovModel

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
    if (mv.config or {}).get("method") != "lambda":
        raise HybridUnavailable(f"Phiên bản {mv.version} dùng phương pháp cũ ({mv.method}) – engine hiện phục vụ công thức λ; "
                                "kích hoạt một phiên bản hybrid-lambda-* (scripts/build_hybrid → extend_hybrid_catalog)")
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
    parts = {k: ([], [], []) for k in C.COURSE_KEYS}     # hàng, cột, giá trị → CSR (lil từng phần tử chậm khi n lớn)
    for cid, key, w in db.execute(select(M.CourseChunk.course_id, M.CourseChunk.chunk_key, M.CourseChunkLexical.weights)
                                  .join(M.CourseChunkLexical, M.CourseChunkLexical.chunk_id == M.CourseChunk.id)
                                  .where(M.CourseChunkLexical.model_version_id == mv.id)):
        coo = w.to_coo()
        r_, c_, v_ = parts[key]
        r_.append(np.full(coo.nnz, pos[cid], np.int64)); c_.append(coo.col.astype(np.int64)); v_.append(coo.data.astype(np.float32))
    D = {k: sp.csr_matrix((np.concatenate(v) if v else np.zeros(0, np.float32),
                           (np.concatenate(r) if r else np.zeros(0, np.int64), np.concatenate(c) if c else np.zeros(0, np.int64))),
                          shape=(n, V), dtype=np.float32) for k, (r, c, v) in parts.items()}
    vocab = [t for (t,) in db.execute(select(M.LexicalTerm.term).where(M.LexicalTerm.model_version_id == mv.id)
                                     .order_by(M.LexicalTerm.term_id))]
    if len(vocab) != V:
        raise HybridUnavailable(f"Từ điển có {len(vocab)} thuật ngữ, phiên bản yêu cầu {V}")
    feats = {"lexical": [], "semantic": []}
    for f in db.scalars(select(M.FusionWeight).where(M.FusionWeight.model_version_id == mv.id).order_by(M.FusionWeight.position)):
        feats[f.family].append({"side": f.query_side, "q": f.query_chunk, "d": f.doc_chunk, "agg": f.aggregation,
                                "importance": f.coef})
    # CF học máy (artifacts, kiểm tra sha256)
    adir = get_settings().artifacts_dir / mv.artifact_dir
    for name, h in mv.artifact_sha256.items():
        p = adir / name
        if not p.exists() or _sha256(p) != h:
            raise HybridUnavailable(f"Artifact {p} thiếu hoặc không khớp sha256")
    users = {int(k): v for k, v in json.loads((adir / "cf_users.json").read_text()).items()}
    cfi = mv.config.get("cf") or {}
    n_cf = int(cfi.get("n_items") or n)
    if n_cf > n:
        raise HybridUnavailable(f"Mô hình CF có {n_cf} khóa nhưng DB chỉ có {n}")
    # Chế độ CF (NCF) đã gỡ khỏi ứng dụng (18/12/2026): không nạp ncf.pt; công thức λ không dùng NCF.
    from recsys.hybrid.content import ContentModel
    content = {}
    for fam, c in mv.config["content"].items():
        if len(feats[fam]) != int(c["n_features"]):
            raise HybridUnavailable(f"{fam}: {len(feats[fam])} ô trong DB, mô hình XGBoost cần {c['n_features']}")
        content[fam] = ContentModel(adir / c["model_file"], c["best_iteration"], c["n_features"])
    pair_fill = {fam: {tuple(key.split("|")): float(v) for key, v in d.items()}
                 for fam, d in (mv.config.get("pair_fill") or {}).items()}
    C.apply_cf_labels(cfi)
    fm = mv.config["formula"]
    return HybridBundle(version=mv.version, method=mv.method, metrics=mv.metrics, config=mv.config,
                        course_ids=[k for _, k, _ in courses], chunk_text=text, HAS=HAS, E=E, D=D, vocab=vocab,
                        k1=mv.bm25_k1, b=mv.bm25_b, features=feats, content=content, mu=float(fm["mu"]),
                        beta=float(fm["beta"]), ncf=None, cf_users=users, tokenizer=mv.tokenizer,
                        embedding_model=em.name, pair_fill=pair_fill,
                        lam_max=float(fm.get("lambda_max", 1.0)))


def popularity(db: Session, n: int) -> np.ndarray:
    """log(1 + số lượt 'đã học') của từng khóa – từ mọi lượt hiện có (không chỉ dữ liệu gốc); chỉ dùng phá hòa điểm."""
    rows = db.connection().exec_driver_sql(
        "SELECT c.vector_index, count(*) FROM interactions i JOIN courses c ON c.id = i.course_id "
        "WHERE i.status = ANY(%(s)s) GROUP BY c.vector_index", {"s": list(M.LEARNED_STATUSES)}).fetchall()
    cnt = np.zeros(n, np.float32)
    for vi, c in rows:
        cnt[int(vi)] = c
    return np.log1p(cnt).astype(np.float32)


def markov_model(db: Session, n: int) -> MarkovModel:
    """Ma trận lượt chuyển từ mọi lượt "đã học" trong DB: hai khóa liền nhau trong lịch sử một người (ngày, rồi id)."""
    import pandas as pd
    rows = db.connection().exec_driver_sql(
        "SELECT i.user_id, c.vector_index, i.interaction_date, i.id FROM interactions i JOIN courses c ON c.id = i.course_id "
        "WHERE i.status = ANY(%(s)s)", {"s": list(M.LEARNED_STATUSES)}).fetchall()
    df = pd.DataFrame(rows, columns=["u", "i", "ngay", "ord"])
    return MarkovModel.from_history(df, n)


def interactions_stamp(db: Session) -> tuple:
    return tuple(db.execute(select(func.count(), func.max(M.Interaction.updated_at), func.max(M.Interaction.id))
                            .where(M.Interaction.status.in_(M.LEARNED_STATUSES))).one())


def catalog(db: Session) -> list[CourseMeta]:
    c = M.Course
    rows = db.execute(select(c.vector_index, c.course_key, c.title, c.skills_text, c.required_skills_text, c.domain,
                             c.subdomain, c.series, c.series_order, c.prerequisite_source, c.level, c.learners_in_data,
                             c.rating, c.rating_count))
    return [CourseMeta(idx=r.vector_index, course_id=r.course_key, title=r.title, skills=split_list(r.skills_text),
                       required=split_list(r.required_skills_text), domains=split_list(r.domain),
                       subdomains=split_list(r.subdomain), series=r.series, series_order=r.series_order,
                       prereq_source=r.prerequisite_source, level=r.level, learners=r.learners_in_data,
                       rating=r.rating, rating_count=r.rating_count)
            for r in rows]


class HybridRuntime:
    """Một engine lai dùng chung trong tiến trình; tự nạp lại khi đổi phiên bản; dựng lại Markov / độ phổ biến khi có
    lượt học mới."""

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
                    self._engine = HybridEngine(B, catalog(db), popularity(db, B.n_items), markov_model(db, B.n_items))
                    self._stamp, self.loaded_at, self.error = stamp, time.time(), None
                    log.info("Nạp mô hình lai %s trong %.1fs", B.version, time.time() - t)
                elif stamp != self._stamp:
                    e = self._engine
                    e.set_online(popularity(db, e.n), markov_model(db, e.n))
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
PROFILE_SQL = """
    SELECT p.user_id, u.dataset_user_id, p.field_cip_code, cp.definition AS field_description, cp.title AS field_name,
           p.interests, o.description AS career_description, o.title AS career_name
    FROM learner_profiles p
    JOIN users u ON u.id = p.user_id
    LEFT JOIN cip_programs cp ON cp.code = p.field_cip_code
    LEFT JOIN onet_occupations o ON o.code = p.career_onet_code
    WHERE {where}
"""


def _chunks_of(r) -> tuple[dict[str, str], dict[str, str]]:
    """Một dòng PROFILE_SQL → (chunk, nguồn). Chỉ giá trị THUỘC DANH MỤC (có mã) mới thành chunk. Ngành = định nghĩa CIP 2020 của mã, nghề = mô tả O*NET (notebook: "mô tả
    thay tên"); không có mô tả thì dùng tên."""
    ch = profile_chunks(r.field_description, r.field_name, r.interests, r.career_description, r.career_name)
    src = {"field": "cip_programs.definition" if r.field_description else "cip_programs.title",
           "career": "onet_occupations.description" if r.career_description else "onet_occupations.title",
           "interests": "learner_profiles.interests"}
    return {k: v for k, v in ch.items() if v}, src


# Ngành / nghề BỔ SUNG (lựa chọn thứ 2…5, learner_profile_extras) → chunk "field_k" / "career_k": cùng loại văn bản với
# lựa chọn chính (định nghĩa CIP / mô tả nghề O*NET), dựng bằng cùng hàm core.profile_chunks.
EXTRA_SQL = """
    SELECT e.kind, e.position, cp.definition AS field_description, cp.title AS field_name,
           o.description AS career_description, o.title AS career_name
    FROM learner_profile_extras e
    LEFT JOIN cip_programs cp ON cp.code = e.cip_code
    LEFT JOIN onet_occupations o ON o.code = e.onet_code
    WHERE e.user_id = :u
    ORDER BY e.kind, e.position
"""


def _extra_chunks(db: Session, user_id: int) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """→ ({chunk: văn bản}, {chunk: nguồn}, {chunk: tên ngành / nghề}) của các lựa chọn bổ sung."""
    texts, src, names = {}, {}, {}
    for r in db.execute(sql_text(EXTRA_SQL), {"u": user_id}):
        key = C.variant_key(r.kind, int(r.position))
        if r.kind == "field":
            t = profile_chunks(r.field_description, r.field_name, None, None, None)["field"]
            src[key] = "cip_programs.definition" if r.field_description else "cip_programs.title"
            names[key] = r.field_name
        else:
            t = profile_chunks(None, None, None, r.career_description, r.career_name)["career"]
            src[key] = "onet_occupations.description" if r.career_description else "onet_occupations.title"
            names[key] = r.career_name
        if t:
            texts[key] = t
    return texts, {k: v for k, v in src.items() if k in texts}, {k: v for k, v in names.items() if k in texts}


def profile_chunk_texts(db: Session, p: M.LearnerProfile | None) -> tuple[dict[str, str], dict[str, str]]:
    """→ ({chunk: văn bản}, {chunk: nguồn}). Chunk "career" = mô tả nghề O*NET của mã đã chọn (không dùng tên nghề).
    Nhiều ngành / nghề: lựa chọn thứ k ≥ 2 là chunk "field_k" / "career_k" (recsys.hybrid.config.variant_key)."""
    if p is None:
        return {}, {}
    r = db.execute(sql_text(PROFILE_SQL.format(where="p.user_id = :u")), {"u": p.user_id}).one_or_none()
    texts, src = _chunks_of(r) if r is not None else ({}, {})
    if texts.get("field") or texts.get("career"):       # bổ sung chỉ có khi đã có lựa chọn chính
        et, es, _ = _extra_chunks(db, p.user_id)
        texts, src = {**texts, **et}, {**src, **es}
    return texts, src


def profile_chunk_names(db: Session, p: M.LearnerProfile) -> dict[str, str]:
    """{chunk: tên ngành / nghề đã chọn} – để câu giải thích nêu đúng ngành / nghề khớp nhất với khóa."""
    names = {k: v for k, v in (("field", p.field_of_study), ("career", p.career_goal)) if v}
    return {**names, **_extra_chunks(db, p.user_id)[2]}


def dataset_profile_chunks(db: Session) -> dict[int, dict[str, str]]:
    """dataset_user_id → chunk hồ sơ, đúng hàm phục vụ dùng – để huấn luyện / mở rộng mô hình khớp với lúc phục vụ."""
    rows = db.execute(sql_text(PROFILE_SQL.format(where="u.is_dataset_user AND u.dataset_user_id IS NOT NULL"))).all()
    return {int(r.dataset_user_id): _chunks_of(r)[0] for r in rows}


def sync_profile_chunks(db: Session, user_id: int, encode: bool = True) -> tuple[dict[str, str], dict[str, np.ndarray]]:
    """Đồng bộ chunk hồ sơ + vector BGE-M3 (chỉ mã hóa chunk mới / đã đổi). Trả (chunk, vector)."""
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
                         field_name=p.field_of_study, profile_names=profile_chunk_names(db, p),
                         cache_key=f"u{user.id}")
