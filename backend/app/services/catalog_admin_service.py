"""Quản trị viên thêm khóa học / người dùng mới.

Khóa học mới vào ngay mô hình gợi ý đang phục vụ, KHÔNG huấn luyện lại và KHÔNG đổi điểm của các khóa đã có:
- 6 chunk (tên, kỹ năng đạt được, mục tiêu, kỹ năng đầu vào, mô tả, nội dung) dựng bằng đúng hàm `course_chunks`
  của lúc build (scripts/extend_hybrid_catalog.py);
- BGE-M3: vector của từng chunk bằng cùng bộ mã hóa (`semantic_encoder`, chuẩn hóa L2);
- BM25: từ điển, k1, b của phiên bản đang hoạt động; IDF và độ dài TB lấy từ catalog hiện tại (`bm25_rows`) – từ
  không có trong từ điển bị bỏ qua, như khi biến đổi một tài liệu mới bằng mô hình đã fit;
- XGBoost 54 ô, μ, β, λmax giữ nguyên; Markov của khóa mới bằng 0 cho tới khi có người học.
Sau khi ghi, engine được nạp lại ở request kế tiếp (`hybrid_runtime.reset`).
"""
from __future__ import annotations

import hashlib
import re
import secrets
import unicodedata

import numpy as np
from pgvector import SparseVector
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import AppError, ServiceUnavailable
from app.core.security import hash_password
from app.db import models as M
from app.schemas import AdminCourseCreate, AdminUserCreate
from app.services.common import card, log_event
from recsys.hybrid import config as C
from recsys.hybrid.core import bm25_rows, course_chunks, idf_from_weights
from recsys.hybrid.encoder import SemanticEncoderUnavailable, semantic_encoder


def _sha1(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


# ====================================================================== người dùng
def create_user(db: Session, admin: M.User, data: AdminUserCreate) -> dict:
    email = data.email.lower()
    if db.scalar(select(M.User.id).where(func.lower(M.User.email) == email)):
        raise AppError(409, "email_taken", "Email đã được sử dụng")
    u = M.User(email=email, password_hash=hash_password(data.password), full_name=data.full_name, role=data.role)
    db.add(u)
    db.flush()
    db.add(M.LearnerProfile(user_id=u.id))
    db.commit()
    log_event(db, admin.id, "admin_create_user", detail=f"{u.id} {email} role={u.role}")
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role, "is_active": u.is_active,
            "is_dataset_user": False, "dataset_user_id": None, "created_at": u.created_at, "last_login_at": None,
            "n_interactions": 0}


# ====================================================================== khóa học
def _slug(title: str, db: Session) -> str:
    s = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:150] or "course"
    out, k = s, 2
    while db.scalar(select(M.Course.id).where(M.Course.slug == out)):
        out, k = f"{s}-{k}", k + 1
    return out


def _canonical_tags(db: Session, kinds: tuple[str, ...], names: list[str]) -> dict[str, str]:
    """Tên nhãn → cách viết đã có trong catalog (không phân biệt hoa thường), để bộ lọc / bảng đếm không tách đôi
    "Python" và "python". Kỹ năng đạt được và kỹ năng đầu vào dùng chung một cách viết. Tên mới giữ nguyên."""
    if not names:
        return {}
    have = {n.lower(): n for (n,) in db.execute(select(M.CourseTag.name).distinct()
                                                .where(M.CourseTag.kind.in_(kinds),
                                                       func.lower(M.CourseTag.name).in_([x.lower() for x in names])))}
    return {n: have.get(n.lower(), n) for n in names}


def create_course(db: Session, admin: M.User, data: AdminCourseCreate) -> dict:
    from app.services.hybrid_service import hybrid_runtime
    if db.scalar(select(M.Course.id).where(func.lower(M.Course.title) == data.title.lower())):
        raise AppError(409, "course_exists", "Đã có khóa học cùng tên")
    if data.series and db.scalar(select(M.Course.id).where(M.Course.series == data.series,
                                                           M.Course.series_order == data.series_order)):
        raise AppError(409, "series_order_taken", f"Chuỗi “{data.series}” đã có khóa thứ {data.series_order}")

    skills_text = "; ".join(data.skills) or None
    required_text = "; ".join(data.required_skills) or None
    ch = course_chunks(data.title, skills_text, data.learning_objectives, required_text, data.description, data.content)
    keys = [k for k in C.COURSE_KEYS if ch[k]]

    # ---- mô hình đang phục vụ: từ điển, k1, b, ma trận BM25 của catalog (thống kê IDF)
    eng = hybrid_runtime.engine(db)
    B = eng.B
    mv = db.scalar(select(M.RecModelVersion).where(M.RecModelVersion.is_active))
    if mv is None or mv.version != B.version:
        raise ServiceUnavailable("Phiên bản mô hình vừa thay đổi – thử lại", "engine_reloading")
    avgdl = dict(db.execute(select(M.CourseChunk.chunk_key, func.avg(M.CourseChunk.bm25_doc_len))
                            .where(M.CourseChunk.bm25_doc_len > 0).group_by(M.CourseChunk.chunk_key)).all())
    lex = {}
    for k in keys:
        tf = B.vectorizer.transform([ch[k]])
        lex[k] = (bm25_rows(tf, idf_from_weights(B.D[k]), float(avgdl.get(k) or 0.0), B.k1, B.b).getrow(0),
                  float(tf.sum()))

    # ---- BGE-M3 (chậm nhất – làm trước khi khóa bảng)
    try:
        E = semantic_encoder.encode([ch[k] for k in keys])
    except SemanticEncoderUnavailable as e:
        raise ServiceUnavailable(f"Mô hình {C.SEM_MODEL} không tải được: {e}", "model_unavailable") from e

    # ---- ghi DB: một giao dịch; khóa bảng courses để vector_index liên tục 0..n-1
    db.execute(text("LOCK TABLE courses IN SHARE ROW EXCLUSIVE MODE"))
    vi = int(db.scalar(select(func.coalesce(func.max(M.Course.vector_index), -1)))) + 1
    c = M.Course(course_key=f"admin_{secrets.token_hex(6)}", vector_index=vi, slug=_slug(data.title, db),
                 title=data.title, description=data.description, content=data.content,
                 n_modules=data.n_modules, learning_objectives=data.learning_objectives,
                 skills_text=skills_text, required_skills_text=required_text,
                 prerequisite_source=("spec_prev" if data.series and data.series_order and data.series_order > 1
                                      else "text" if required_text else "explicit_none"),
                 level=data.level, language=data.language, domain="; ".join(data.domains) or None,
                 subdomain="; ".join(data.subdomains) or None, specialization=data.series, series=data.series,
                 series_order=data.series_order, partner=data.partner, instructors=data.instructors,
                 duration_hours=data.duration_hours, learners_in_data=0, in_specialization=bool(data.series),
                 is_active=data.is_active)
    db.add(c)
    db.flush()
    skill = ("gained", "required")
    tags = [{"course_id": c.id, "kind": kind, "name": canon}
            for kind, kinds, names in (("gained", skill, data.skills), ("required", skill, data.required_skills),
                                       ("domain", ("domain",), data.domains), ("subdomain", ("subdomain",), data.subdomains))
            for canon in _canonical_tags(db, kinds, names).values()]
    if tags:
        db.execute(insert(M.CourseTag).values(tags).on_conflict_do_nothing())
    terms = {}
    for r, k in enumerate(keys):
        w, dl = lex[k]
        db.add(M.CourseChunk(course_id=c.id, chunk_key=k, content=ch[k], n_chars=len(ch[k]), content_sha1=_sha1(ch[k]),
                             embedding=E[r], bm25_doc_len=dl,
                             bm25=SparseVector({int(j): float(v) for j, v in zip(w.indices, w.data)}, mv.vocab_size)))
        terms[k] = int(w.nnz)
    db.commit()
    hybrid_runtime.reset()                       # request kế tiếp nạp lại engine có khóa mới
    log_event(db, admin.id, "admin_create_course", course_id=c.id, detail=f"vector_index={vi} chunks={','.join(keys)}")
    return {**card(c), "vector_index": vi, "n_recommended": 0, "n_interactions": 0,
            "index": {"model_version": mv.version, "chunks": keys, "bm25_terms": terms,
                      "vector_dim": int(E.shape[1]) if len(keys) else 0}}
