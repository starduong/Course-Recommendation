"""Lược đồ cơ sở dữ liệu (PostgreSQL 17 + pgvector)."""
from __future__ import annotations

from datetime import date, datetime

import numpy as np
from pgvector.sqlalchemy import Vector
from sqlalchemy import (BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer,
                        String, Text, UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from recsys.config import EMBED_DIM

from .session import Base

# Thời điểm UTC dạng TIMESTAMP (không múi giờ) – giữ cùng ngữ nghĩa với dữ liệu cũ.
NOW = func.timezone("UTC", func.now())

# Trạng thái lượt học (interactions.status).
# - in_progress / completed: "đã học" -> thuộc lịch sử dùng cho gợi ý, Knowledge & Skills, bộ lọc khóa đã học.
# - not_learned: "chưa học" -> bản ghi được GIỮ LẠI (không xóa lịch sử) nhưng bị loại khỏi mọi tính toán
#   như thể người học chưa học khóa này. Học lại (enroll) sẽ chuyển về in_progress / completed.
LEARNED_STATUSES = ("in_progress", "completed")
NOT_LEARNED = "not_learned"
INTERACTION_STATUSES = (*LEARNED_STATUSES, NOT_LEARNED)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(100))
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False, default="user")  # user | admin
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_dataset_user: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dataset_user_id: Mapped[int | None] = mapped_column(BigInteger, unique=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)

    profile: Mapped[LearnerProfile | None] = relationship(back_populates="user", uselist=False,
                                                          cascade="all, delete-orphan")
    __table_args__ = (Index("ix_users_dataset_user_id", "dataset_user_id"), Index("ix_users_role", "role"))


class LearnerProfile(Base):
    __tablename__ = "learner_profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    field_of_study: Mapped[str | None] = mapped_column(String(255))        # ngành học
    interests: Mapped[str | None] = mapped_column(String(1000))            # sở thích, phân tách '; '
    career_goal: Mapped[str | None] = mapped_column(String(255))           # mục tiêu nghề nghiệp
    # 3 cột dưới không còn dùng trên giao diện / API (giữ cột để không mất dữ liệu cũ, xem docs/DATABASE.md)
    education_level: Mapped[str | None] = mapped_column(String(100))       # (ngừng dùng) trình độ học vấn
    current_knowledge: Mapped[str | None] = mapped_column(Text())      # (ngừng dùng) kiến thức tự mô tả
    learning_goals: Mapped[str | None] = mapped_column(Text())         # (ngừng dùng) mục tiêu học tập
    learning_history_note: Mapped[str | None] = mapped_column(Text())  # lịch sử học tập ngoài hệ thống
    # biểu diễn ngữ nghĩa
    profile_text: Mapped[str | None] = mapped_column(Text())
    profile_vector: Mapped[np.ndarray | None] = mapped_column(Vector(EMBED_DIM))   # pgvector, chuẩn hóa L2
    career_vector: Mapped[np.ndarray | None] = mapped_column(Vector(EMBED_DIM))
    vector_model: Mapped[str | None] = mapped_column(String(100))
    vector_dim: Mapped[int | None] = mapped_column(Integer)
    vector_updated_at: Mapped[datetime | None] = mapped_column(DateTime)
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW, onupdate=NOW)

    user: Mapped[User] = relationship(back_populates="profile")


class ProfileSkill(Base):
    __tablename__ = "profile_skills"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # (NGỪNG DÙNG) Bảng giữ lại để không phải migration phá hủy; API/UI không còn đọc/ghi.
    # - current: kỹ năng tự khai báo -> thay bằng Knowledge & Skills tổng hợp từ ky_nang_dat_duoc của khóa đã học.
    # - desired: "Skills to Develop" -> đã bỏ khỏi User Profile và phần giải thích gợi ý.
    kind: Mapped[str] = mapped_column(String(10), nullable=False)  # desired | current
    skill_name: Mapped[str] = mapped_column(String(200), nullable=False)
    level: Mapped[str | None] = mapped_column(String(20))  # beginner | intermediate | advanced
    __table_args__ = (UniqueConstraint("user_id", "kind", "skill_name", name="uq_profile_skill"),)


class Course(Base):
    __tablename__ = "courses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    course_key: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)    # courseId gốc
    vector_index: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)     # hàng trong ma trận embedding
    slug: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text())
    content: Mapped[str | None] = mapped_column(Text())
    n_modules: Mapped[int | None] = mapped_column(Integer)
    n_lessons: Mapped[int | None] = mapped_column(Integer)
    learning_objectives: Mapped[str | None] = mapped_column(Text())
    skills_text: Mapped[str | None] = mapped_column(Text())
    required_skills_text: Mapped[str | None] = mapped_column(Text())
    recommended_background: Mapped[str | None] = mapped_column(Text())
    prerequisite_raw: Mapped[str | None] = mapped_column(Text())
    prerequisite_source: Mapped[str | None] = mapped_column(String(30))
    level: Mapped[str | None] = mapped_column(String(20))
    language: Mapped[str | None] = mapped_column(String(10))
    domain: Mapped[str | None] = mapped_column(String(300))
    subdomain: Mapped[str | None] = mapped_column(String(300))
    specialization: Mapped[str | None] = mapped_column(String(300))
    series: Mapped[str | None] = mapped_column(String(300))
    series_order: Mapped[int | None] = mapped_column(Integer)
    selection_group: Mapped[str | None] = mapped_column(String(20))
    partner: Mapped[str | None] = mapped_column(String(300))
    instructors: Mapped[str | None] = mapped_column(String(1000))
    duration_hours: Mapped[float | None] = mapped_column(Float)
    rating: Mapped[float | None] = mapped_column(Float)
    rating_count: Mapped[int | None] = mapped_column(Integer)
    review_count: Mapped[int | None] = mapped_column(Integer)
    enrollment_count: Mapped[int | None] = mapped_column(Integer)
    learners_in_data: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    in_specialization: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    embedding_text: Mapped[str | None] = mapped_column(Text())
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    __table_args__ = (Index("ix_courses_level", "level"), Index("ix_courses_series", "series", "series_order"))


class Skill(Base):
    __tablename__ = "skills"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)


class CourseSkill(Base):
    __tablename__ = "course_skills"
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), primary_key=True)  # gained | required
    __table_args__ = (Index("ix_course_skills_skill", "skill_id", "kind"),)


class CourseCategory(Base):
    __tablename__ = "course_categories"
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), primary_key=True)  # domain | subdomain
    name: Mapped[str] = mapped_column(String(150), primary_key=True)
    __table_args__ = (Index("ix_course_categories_name", "kind", "name"),)


class CourseEmbedding(Base):
    __tablename__ = "course_embeddings"
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True)
    model_name: Mapped[str] = mapped_column(String(100), primary_key=True)
    dim: Mapped[int] = mapped_column(Integer, nullable=False)
    vector: Mapped[np.ndarray] = mapped_column(Vector(EMBED_DIM), nullable=False)  # pgvector vector(1024), chuẩn hóa L2
    norm: Mapped[float] = mapped_column(Float, nullable=False)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)


class Interaction(Base):
    """Lịch sử học: mỗi dòng là một khóa người học đã đăng ký / hoàn thành (dùng làm lịch sử cho gợi ý).

    Chỉ các dòng có status thuộc LEARNED_STATUSES được xem là "đã học"; status = not_learned được giữ để truy vết.
    """
    __tablename__ = "interactions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)  # in_progress | completed | not_learned
    rating: Mapped[int | None] = mapped_column(Integer)
    interaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="web")  # dataset | web
    dataset_split: Mapped[str | None] = mapped_column(String(5))  # train | val | test
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW, onupdate=NOW)
    __table_args__ = (UniqueConstraint("user_id", "course_id", name="uq_interaction_user_course"),
                      Index("ix_interactions_course", "course_id"))


class SavedCourse(Base):
    __tablename__ = "saved_courses"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    event_type: Mapped[str] = mapped_column(String(30), nullable=False)
    course_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id"))
    detail: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    __table_args__ = (Index("ix_activity_user_time", "user_id", "created_at"), Index("ix_activity_type_time", "event_type", "created_at"))


class SearchLog(Base):
    __tablename__ = "search_logs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    query: Mapped[str] = mapped_column(String(1000), nullable=False)
    mode: Mapped[str] = mapped_column(String(10), nullable=False)  # semantic | keyword
    top_k: Mapped[int] = mapped_column(Integer, nullable=False)
    n_results: Mapped[int] = mapped_column(Integer, nullable=False)
    top_course_ids: Mapped[str | None] = mapped_column(String(400))
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    __table_args__ = (Index("ix_search_user_time", "user_id", "created_at"),)


class RecommendationRun(Base):
    __tablename__ = "recommendation_runs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    preset: Mapped[str] = mapped_column(String(30), nullable=False)
    weights: Mapped[str] = mapped_column(String(400), nullable=False)
    n_history: Mapped[int] = mapped_column(Integer, nullable=False)
    n_candidates: Mapped[int] = mapped_column(Integer, nullable=False)
    has_profile_vector: Mapped[bool] = mapped_column(Boolean, nullable=False)
    ncf_available: Mapped[bool] = mapped_column(Boolean, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    artifact_version: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    items: Mapped[list[RecommendationItem]] = relationship(cascade="all, delete-orphan")
    __table_args__ = (Index("ix_recruns_user_time", "user_id", "created_at"),)


class RecommendationItem(Base):
    __tablename__ = "recommendation_items"
    run_id: Mapped[int] = mapped_column(ForeignKey("recommendation_runs.id", ondelete="CASCADE"), primary_key=True)
    rank: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    components: Mapped[str] = mapped_column(String(1000), nullable=False)  # JSON đóng góp từng thành phần
    # JSON dữ kiện đã rút gọn + ẩn danh dùng cho tầng giải thích LLM (NULL với các run cũ)
    facts: Mapped[str | None] = mapped_column(Text())


class LlmExplanation(Base):
    """Cache câu giải thích LLM đã QUA bộ kiểm tra độ trung thực.

    cache_key = sha256(dữ kiện của khóa + dữ kiện người học + prompt_version + model). Không lưu user_id:
    hai người có cùng dữ kiện dùng chung câu giải thích; dữ kiện đổi → key đổi.
    """
    __tablename__ = "llm_explanations"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    cache_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    model: Mapped[str] = mapped_column(String(60), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False)
    summary: Mapped[str] = mapped_column(Text(), nullable=False)
    bullets: Mapped[str] = mapped_column(Text(), nullable=False)  # JSON list[str]
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    hits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    last_used_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    __table_args__ = (Index("ix_llmexpl_course", "course_id"), Index("ix_llmexpl_last_used", "last_used_at"))


class ModelRegistry(Base):
    __tablename__ = "model_registry"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    version: Mapped[str] = mapped_column(String(30), nullable=False)
    file_name: Mapped[str] = mapped_column(String(200), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    info: Mapped[str | None] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    __table_args__ = (UniqueConstraint("name", "version", name="uq_model_version"),)
