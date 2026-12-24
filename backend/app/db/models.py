"""Lược đồ cơ sở dữ liệu (PostgreSQL 17 + pgvector)."""
from __future__ import annotations

from datetime import date, datetime

import numpy as np
from pgvector.sqlalchemy import Vector
from pgvector.sqlalchemy import HALFVEC, SPARSEVEC
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, ForeignKeyConstraint,
                        Index, Integer, SmallInteger, String, Text, UniqueConstraint, func, text)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from recsys.config import EMBED_DIM

from .session import Base

# Thời điểm UTC dạng TIMESTAMP (không múi giờ) – giữ cùng ngữ nghĩa với dữ liệu cũ.
NOW = func.timezone("UTC", func.now())

# Trạng thái lượt học (interactions.status).
# - completed: "đã học" -> thuộc lịch sử dùng cho gợi ý, Knowledge & Skills, bộ lọc khóa đã học. Ứng dụng chỉ có MỘT
#   trạng thái đã học (từ 20/12/2026 bỏ in_progress – mọi lượt in_progress cũ đã gộp thành completed).
# - not_learned: "chưa học" -> bản ghi được GIỮ LẠI (không xóa lịch sử) nhưng bị loại khỏi mọi tính toán
#   như thể người học chưa học khóa này. Học lại (enroll / Mark completed) sẽ chuyển về completed.
LEARNED_STATUSES = ("completed",)
NOT_LEARNED = "not_learned"
INTERACTION_STATUSES = (*LEARNED_STATUSES, NOT_LEARNED)
_in = lambda col, keys: f"{col} IN ({', '.join(repr(k) for k in keys)})"  # noqa: E731  – CHECK col IN (…)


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
    __table_args__ = (Index("ix_users_dataset_user_id", "dataset_user_id"), Index("ix_users_role", "role"),
                      CheckConstraint("role IN ('user', 'admin')", name="ck_user_role"))


class LearnerProfile(Base):
    __tablename__ = "learner_profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    field_of_study: Mapped[str | None] = mapped_column(String(255))        # ngành học
    interests: Mapped[str | None] = mapped_column(String(1000))            # sở thích, phân tách '; '
    career_goal: Mapped[str | None] = mapped_column(String(255))           # mục tiêu nghề nghiệp
    # Chuẩn hóa theo danh mục (docs/TAXONOMY.md, scripts/migrate_taxonomy.py):
    # - field_of_study  = tên CIP 2020 (6 chữ số) của field_cip_code (mã Reserved / đã dời / đã xóa không được chọn);
    # - career_goal     = tên nghề O*NET-SOC 2019 của career_onet_code, hoặc tên nhóm SOC major nếu chỉ chọn nhóm.
    # Tài khoản dataset giữ nguyên văn bản gốc; mã ngành lấy từ bảng tra nganh_cip.json của notebook, mã nghề từ bảng
    # tra Kaggle. Chunk "field" của mô hình = ĐỊNH NGHĨA CIP của mã (notebook: "mô tả thay tên").
    field_cip_code: Mapped[str | None] = mapped_column(ForeignKey("cip_programs.code"))
    career_onet_code: Mapped[str | None] = mapped_column(ForeignKey("onet_occupations.code"))
    career_soc_major: Mapped[str | None] = mapped_column(ForeignKey("soc_major_groups.code"))
    field_input: Mapped[str | None] = mapped_column(String(255))     # chữ người học đã gõ trước khi chọn mã
    career_input: Mapped[str | None] = mapped_column(String(255))
    field_match: Mapped[str | None] = mapped_column(String(20))      # cách ra mã: code | rule | exact_name | dataset_map | lexical | semantic | browse | user_pick
    career_match: Mapped[str | None] = mapped_column(String(20))     # exact_title | alt_title | dataset_map | lexical | semantic | soc_major | user_pick
    # Biểu diễn của mô hình nằm ở learner_profile_chunks (+ _embeddings); câu tóm tắt hồ sơ tính khi đọc
    # (recsys.components.profile_text). Các cột cũ (trình độ, kiến thức / mục tiêu tự mô tả, vector nguyên khối…) đã
    # bỏ ngày 17/12/2026 – scripts/migrate_db_optimize.py.
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW, onupdate=NOW)

    user: Mapped[User] = relationship(back_populates="profile")
    # ngành / nghề thứ 2…5 (lựa chọn thứ nhất là các cột field_* / career_* ở trên)
    extras: Mapped[list[LearnerProfileExtra]] = relationship(
        cascade="all, delete-orphan", order_by=lambda: [LearnerProfileExtra.kind, LearnerProfileExtra.position])
    __table_args__ = (
        CheckConstraint("field_cip_code IS NULL OR field_cip_code ~ '^[0-9]{2}\\.[0-9]{4}$'", name="ck_profile_cip_format"),
        CheckConstraint("career_onet_code IS NULL OR career_soc_major = left(career_onet_code, 2) || '-0000'",
                        name="ck_profile_onet_major"),
        # chữ ngành / mục tiêu luôn đi kèm mã: không còn chữ tự do ngoài danh mục CIP 2020 / O*NET-SOC
        CheckConstraint("field_of_study IS NULL OR field_cip_code IS NOT NULL", name="ck_profile_field_coded"),
        # mục tiêu nghề = 1 trong 1.016 nghề O*NET; nhóm SOC major chỉ là thứ bậc suy từ mã nghề, không chọn riêng
        CheckConstraint("career_goal IS NULL OR career_onet_code IS NOT NULL", name="ck_profile_career_onet"),
        CheckConstraint("career_soc_major IS NULL OR career_onet_code IS NOT NULL", name="ck_profile_major_from_onet"),
    )


PROFILE_EXTRA_KINDS = ("field", "career")
MAX_PROFILE_CHOICES = 5          # = recsys.hybrid.config.MAX_PROFILE_CHOICES


class LearnerProfileExtra(Base):
    """Ngành / mục tiêu nghề BỔ SUNG (lựa chọn thứ 2…5) – từ 23/12/2026 người học chọn được nhiều ngành và nhiều nghề.

    Lựa chọn thứ nhất (ngành chính / nghề chính) vẫn nằm ở learner_profiles (field_cip_code, career_onet_code) như mọi
    tài khoản dataset (mỗi người một ngành, một nghề); bảng này chỉ giữ các lựa chọn thêm, theo đúng thứ tự người học
    chọn. Mọi mã là khóa ngoại tới danh mục chuẩn (CIP 2020 / O*NET-SOC 2019); cùng một mã không lặp lại trong hồ sơ
    (UNIQUE + kiểm tra trùng lựa chọn chính ở taxonomy_service.apply_choices). Chỉ ghi qua taxonomy_service."""
    __tablename__ = "learner_profile_extras"
    user_id: Mapped[int] = mapped_column(ForeignKey("learner_profiles.user_id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(6), primary_key=True)            # field | career
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)     # 2…5 (1 = lựa chọn chính ở learner_profiles)
    cip_code: Mapped[str | None] = mapped_column(ForeignKey("cip_programs.code"))
    onet_code: Mapped[str | None] = mapped_column(ForeignKey("onet_occupations.code"))
    input_text: Mapped[str | None] = mapped_column(String(255))      # chữ người học gõ trước khi chọn
    match_method: Mapped[str | None] = mapped_column(String(20))     # như learner_profiles.field_match / career_match
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    __table_args__ = (
        CheckConstraint(_in("kind", PROFILE_EXTRA_KINDS), name="ck_profile_extra_kind"),
        CheckConstraint(f"position BETWEEN 2 AND {MAX_PROFILE_CHOICES}", name="ck_profile_extra_position"),
        CheckConstraint("(kind = 'field' AND cip_code IS NOT NULL AND onet_code IS NULL) OR "
                        "(kind = 'career' AND onet_code IS NOT NULL AND cip_code IS NULL)", name="ck_profile_extra_code"),
        UniqueConstraint("user_id", "cip_code", name="uq_profile_extra_cip"),
        UniqueConstraint("user_id", "onet_code", name="uq_profile_extra_onet"),
    )


# ---------------------------------------------------------------- danh mục chuẩn (docs/TAXONOMY.md)
class CipProgram(Base):
    """CIP 2020 (NCES, Classification of Instructional Programs) mức 6 chữ số – 2.325 mã; 2.143 chọn được (bỏ mã
    "Reserved" và mã đã dời / xóa ở bản 2020). Thứ bậc: family (2 số) › series (4 số) › program (6 số)."""
    __tablename__ = "cip_programs"
    code: Mapped[str] = mapped_column(String(7), primary_key=True)          # 11.0701
    title: Mapped[str] = mapped_column(String(255), nullable=False)         # Computer Science
    definition: Mapped[str] = mapped_column(Text(), nullable=False)          # CIPDefinition – chunk "field" của mô hình
    series_code: Mapped[str] = mapped_column(String(5), nullable=False)     # 11.07
    series_title: Mapped[str] = mapped_column(String(255), nullable=False)
    family_code: Mapped[str] = mapped_column(String(2), nullable=False)     # 11
    family_title: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str | None] = mapped_column(String(30))                  # No substantive changes | New | Moved from | …
    cross_references: Mapped[str | None] = mapped_column(Text())
    examples: Mapped[str | None] = mapped_column(Text())
    selectable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    vector: Mapped[np.ndarray | None] = mapped_column(Vector(EMBED_DIM))   # bge-m3 của "tên. Field of study: …"


class SocMajorGroup(Base):
    """23 nhóm nghề lớn SOC 2018 (11-0000 … 55-0000) – tầng lùi khi chỉ biết lĩnh vực nghề."""
    __tablename__ = "soc_major_groups"
    code: Mapped[str] = mapped_column(String(7), primary_key=True)          # 15-0000
    name: Mapped[str] = mapped_column(String(255), nullable=False)


class OnetOccupation(Base):
    """O*NET-SOC 2019 (O*NET 31.0) – 1.016 nghề, xây trên SOC 2018 (BLS): 867 nghề chi tiết SOC (mã đuôi .00)
    + 149 nghề con O*NET tách từ 76 nghề chi tiết (đuôi .01, .02…). Mã = <nghề chi tiết SOC>.<đuôi O*NET>,
    2 chữ số đầu = 1 trong 23 nhóm nghề lớn SOC. Chỉ lưu 2 cấp SOC suy CHẮC CHẮN từ mã (major, detailed); nhóm nhỏ /
    nhóm nghề SOC (98 / 459) không suy được bằng cách cắt mã nên không lưu."""
    __tablename__ = "onet_occupations"
    code: Mapped[str] = mapped_column(String(10), primary_key=True)         # 15-2051.01
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text())
    soc_detailed: Mapped[str] = mapped_column(String(7), nullable=False)    # 15-2051 = left(code, 7)
    soc_major: Mapped[str] = mapped_column(ForeignKey("soc_major_groups.code"), nullable=False)   # 15-0000
    vector_doc: Mapped[np.ndarray | None] = mapped_column(Vector(EMBED_DIM))    # "tên. mô tả"
    vector_title: Mapped[np.ndarray | None] = mapped_column(Vector(EMBED_DIM))  # riêng tên nghề


class OnetAltTitle(Base):
    """Chức danh thay thế (Alternate Titles + Short Title) và chức danh báo cáo (Sample of Reported Titles)."""
    __tablename__ = "onet_alt_titles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    onet_code: Mapped[str] = mapped_column(ForeignKey("onet_occupations.code", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    title_key: Mapped[str] = mapped_column(String(255), nullable=False)     # goal_key(title)
    vector: Mapped[np.ndarray | None] = mapped_column(HALFVEC(EMBED_DIM))  # tùy chọn (--alt-vectors, ~70 phút CPU)
    __table_args__ = (UniqueConstraint("onet_code", "title", name="uq_onet_alt_title"),
                      Index("ix_onet_alt_titles_key", "title_key"))


class TaxonomyAlias(Base):
    """Bảng tra "giá trị đã chuẩn hóa chữ → mã" (quy ước dự án + kết quả notebook Kaggle) – bước khớp tất định."""
    __tablename__ = "taxonomy_aliases"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)           # field | career
    key: Mapped[str] = mapped_column(String(255), nullable=False)           # nganh_key / goal_key
    raw_example: Mapped[str | None] = mapped_column(String(255))
    cip_code: Mapped[str | None] = mapped_column(ForeignKey("cip_programs.code"))
    onet_code: Mapped[str | None] = mapped_column(ForeignKey("onet_occupations.code"))
    soc_major: Mapped[str | None] = mapped_column(ForeignKey("soc_major_groups.code"))
    method: Mapped[str] = mapped_column(String(20), nullable=False)          # quy_tac | exact_title | llm | …
    needs_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    n_learners: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    __table_args__ = (UniqueConstraint("kind", "key", name="uq_taxonomy_alias"),
                      CheckConstraint("kind IN ('field', 'career')", name="ck_taxonomy_alias_kind"))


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
    partner: Mapped[str | None] = mapped_column(String(300))
    instructors: Mapped[str | None] = mapped_column(String(1000))
    duration_hours: Mapped[float | None] = mapped_column(Float)
    rating: Mapped[float | None] = mapped_column(Float)
    rating_count: Mapped[int | None] = mapped_column(Integer)
    review_count: Mapped[int | None] = mapped_column(Integer)
    enrollment_count: Mapped[int | None] = mapped_column(Integer)
    learners_in_data: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    in_specialization: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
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
    __table_args__ = (Index("ix_course_skills_skill", "skill_id", "kind"),
                      CheckConstraint("kind IN ('gained', 'required')", name="ck_course_skill_kind"))


class CourseCategory(Base):
    __tablename__ = "course_categories"
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), primary_key=True)  # domain | subdomain
    name: Mapped[str] = mapped_column(String(150), primary_key=True)
    __table_args__ = (Index("ix_course_categories_name", "kind", "name"),
                      CheckConstraint("kind IN ('domain', 'subdomain')", name="ck_course_category_kind"))


class Interaction(Base):
    """Lịch sử học: mỗi dòng là một khóa người học đã đăng ký / hoàn thành (dùng làm lịch sử cho gợi ý).

    Chỉ các dòng có status thuộc LEARNED_STATUSES được xem là "đã học"; status = not_learned được giữ để truy vết.
    """
    __tablename__ = "interactions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)  # completed | not_learned
    rating: Mapped[int | None] = mapped_column(Integer)
    interaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="web")  # dataset | web
    dataset_split: Mapped[str | None] = mapped_column(String(5))  # train | val | test
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW, onupdate=NOW)
    __table_args__ = (UniqueConstraint("user_id", "course_id", name="uq_interaction_user_course"),
                      Index("ix_interactions_course", "course_id"),
                      CheckConstraint(_in("status", INTERACTION_STATUSES), name="ck_interaction_status"),
                      CheckConstraint("source IN ('dataset', 'web')", name="ck_interaction_source"),
                      # cf = lượt bổ sung từ dữ liệu huấn luyện CF (scripts/migrate_cf_history.py); web: NULL
                      CheckConstraint("dataset_split IS NULL OR dataset_split IN ('train', 'val', 'test', 'cf')",
                                      name="ck_interaction_split"),
                      # 0 = lượt của bộ dữ liệu không có đánh giá sao
                      CheckConstraint("rating IS NULL OR rating BETWEEN 0 AND 5", name="ck_interaction_rating"))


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


class RecommendationRun(Base):
    __tablename__ = "recommendation_runs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    preset: Mapped[str] = mapped_column(String(30), nullable=False)          # chế độ (mode) của lần gợi ý
    weights: Mapped[dict] = mapped_column(JSONB, nullable=False)            # trọng số từng thành phần
    n_history: Mapped[int] = mapped_column(Integer, nullable=False)
    n_candidates: Mapped[int] = mapped_column(Integer, nullable=False)
    has_profile_vector: Mapped[bool] = mapped_column(Boolean, nullable=False)
    ncf_available: Mapped[bool] = mapped_column(Boolean, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    artifact_version: Mapped[str] = mapped_column(String(60), nullable=False)   # phiên bản rec_model_versions
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    items: Mapped[list[RecommendationItem]] = relationship(cascade="all, delete-orphan")
    __table_args__ = (Index("ix_recruns_user_time", "user_id", "created_at"),)


class RecommendationItem(Base):
    __tablename__ = "recommendation_items"
    run_id: Mapped[int] = mapped_column(ForeignKey("recommendation_runs.id", ondelete="CASCADE"), primary_key=True)
    rank: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    components: Mapped[dict] = mapped_column(JSONB, nullable=False)  # đóng góp (trọng số × z) của từng thành phần


# ====================================================================== lưu trữ vector cho mô hình lai (docs/DATABASE.md §5–6)
# Phương pháp: lai công thức λ · Markov + từ vựng BM25 + ngữ nghĩa BGE-M3 (BaoCao54_Final_can_bang.ipynb, mục 3b). Mỗi KEY
# của khóa học / hồ sơ là một CHUNK riêng (chỉ giữ giá trị), mã hóa riêng → so chunk × chunk (36 ô lịch sử + 18 ô hồ sơ),
# ghép 54 ô bằng XGBoost LambdaMART.
COURSE_CHUNK_KEYS = ("title", "skills", "learn", "prereq", "description", "syllabus")
PROFILE_CHUNK_KEYS = ("field", "career", "interests",
                      # ngành / nghề thứ 2…5 (learner_profile_extras) – recsys.hybrid.config.PROFILE_VARIANT_KEYS
                      "field_2", "field_3", "field_4", "field_5", "career_2", "career_3", "career_4", "career_5")


class EmbeddingModel(Base):
    """Danh mục mô hình mã hóa: mỗi vector lưu kèm model_id → nhiều mô hình / số chiều cùng tồn tại, không lẫn."""
    __tablename__ = "embedding_models"
    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)          # BAAI/bge-m3
    dim: Mapped[int] = mapped_column(Integer, nullable=False)                            # 768
    text_prefix: Mapped[str] = mapped_column(String(40), nullable=False, default="")    # 'query: '
    max_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    normalized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)      # L2 → cosine = tích vô hướng
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)


class RecModelVersion(Base):
    """Một lần huấn luyện mô hình lai (scripts/build_hybrid.py): cấu hình chọn trên val, kết quả val/test, artifact CF.
    Chỉ một phiên bản is_active = true (chỉ mục duy nhất có điều kiện)."""
    __tablename__ = "rec_model_versions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    method: Mapped[str] = mapped_column(String(120), nullable=False)
    embedding_model_id: Mapped[int] = mapped_column(ForeignKey("embedding_models.id"), nullable=False)
    bm25_k1: Mapped[float] = mapped_column(Float, nullable=False)
    bm25_b: Mapped[float] = mapped_column(Float, nullable=False)
    vocab_size: Mapped[int] = mapped_column(Integer, nullable=False)
    tokenizer: Mapped[dict] = mapped_column(JSONB, nullable=False)       # tham số CountVectorizer (TOK_CH)
    config: Mapped[dict] = mapped_column(JSONB, nullable=False)          # công thức λ (μ, β), 2 mô hình XGBoost, NCF, catalog…
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False)         # val / test từng phương pháp + KTC 95%
    artifact_dir: Mapped[str] = mapped_column(String(300), nullable=False)
    artifact_sha256: Mapped[dict] = mapped_column(JSONB, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    __table_args__ = (Index("ux_rec_model_active", "is_active", unique=True, postgresql_where=text("is_active")),)


class CourseChunk(Base):
    """Chunk văn bản của khóa học – chỉ lưu chunk KHÁC RỖNG (thiếu dòng = khóa không có trường đó → ô được fill)."""
    __tablename__ = "course_chunks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    chunk_key: Mapped[str] = mapped_column(String(12), nullable=False)
    content: Mapped[str] = mapped_column(Text(), nullable=False)
    n_chars: Mapped[int] = mapped_column(Integer, nullable=False)
    content_sha1: Mapped[str] = mapped_column(String(40), nullable=False)    # phát hiện vector cũ khi văn bản đổi
    __table_args__ = (UniqueConstraint("course_id", "chunk_key", name="uq_course_chunk"),
                      CheckConstraint(_in("chunk_key", COURSE_CHUNK_KEYS), name="ck_course_chunk_key"),
                      CheckConstraint("length(content) > 0", name="ck_course_chunk_nonempty"))


class CourseChunkEmbedding(Base):
    """Vector dense của chunk khóa học. Cột `vector` không cố định số chiều (nhiều mô hình); ràng buộc số chiều theo
    embedding_models.dim; chỉ mục HNSW dạng biểu thức (vector::vector(dim)) theo từng mô hình – xem migrate_hybrid."""
    __tablename__ = "course_chunk_embeddings"
    chunk_id: Mapped[int] = mapped_column(ForeignKey("course_chunks.id", ondelete="CASCADE"), primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("embedding_models.id"), primary_key=True)
    vector: Mapped[np.ndarray] = mapped_column(Vector(), nullable=False)
    content_sha1: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)


class LexicalTerm(Base):
    """Từ điển BM25 của một phiên bản mô hình (unigram + bigram): term_id = chiều trong sparsevec."""
    __tablename__ = "lexical_terms"
    model_version_id: Mapped[int] = mapped_column(ForeignKey("rec_model_versions.id", ondelete="CASCADE"), primary_key=True)
    term_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    term: Mapped[str] = mapped_column(String(200), nullable=False)
    __table_args__ = (UniqueConstraint("model_version_id", "term", name="uq_lexical_term"),)


class CourseChunkLexical(Base):
    """Vector từ vựng BM25 của chunk: sparsevec(vocab) chứa trọng số idf·tf·(k1+1)/(tf+k1·(1−b+b·dl/avgdl)).
    Điểm cặp (chunk a của khóa đã học / hồ sơ → chunk b của ứng viên) = tích vô hướng giữa vector nhị phân của a với
    sparsevec của b (toán tử <#> của pgvector)."""
    __tablename__ = "course_chunk_lexical"
    chunk_id: Mapped[int] = mapped_column(ForeignKey("course_chunks.id", ondelete="CASCADE"), primary_key=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("rec_model_versions.id", ondelete="CASCADE"), primary_key=True)
    weights: Mapped[object] = mapped_column(SPARSEVEC(), nullable=False)
    n_terms: Mapped[int] = mapped_column(Integer, nullable=False)
    doc_len: Mapped[float] = mapped_column(Float, nullable=False)


class LearnerProfileChunk(Base):
    """Chunk hồ sơ người học: field (định nghĩa CIP), career (mô tả nghề O*NET), interests – dựng lại khi hồ sơ đổi."""
    __tablename__ = "learner_profile_chunks"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    chunk_key: Mapped[str] = mapped_column(String(12), primary_key=True)
    content: Mapped[str] = mapped_column(Text(), nullable=False)
    content_sha1: Mapped[str] = mapped_column(String(40), nullable=False)
    source: Mapped[str] = mapped_column(String(60), nullable=False)        # learner_profiles.career_goal, onet_occupations.description…
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW, onupdate=NOW)
    __table_args__ = (CheckConstraint(_in("chunk_key", PROFILE_CHUNK_KEYS), name="ck_profile_chunk_key"),
                      CheckConstraint("length(content) > 0", name="ck_profile_chunk_nonempty"))


class LearnerProfileChunkEmbedding(Base):
    __tablename__ = "learner_profile_chunk_embeddings"
    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chunk_key: Mapped[str] = mapped_column(String(12), primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("embedding_models.id"), primary_key=True)
    vector: Mapped[np.ndarray] = mapped_column(Vector(), nullable=False)
    content_sha1: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=NOW)
    __table_args__ = (ForeignKeyConstraint(["user_id", "chunk_key"], ["learner_profile_chunks.user_id",
                                                                      "learner_profile_chunks.chunk_key"], ondelete="CASCADE"),)


class FusionWeight(Base):
    """Độ quan trọng (total gain của XGBoost, chuẩn hóa tổng = 1) của từng ô trong 54 ô (36 ô lịch sử + 18 ô hồ sơ)
    của từ vựng / ngữ nghĩa – cột coef giữ tên cũ. Đóng góp của ô cho TỪNG khóa tính bằng SHAP lúc phục vụ."""
    __tablename__ = "fusion_weights"
    model_version_id: Mapped[int] = mapped_column(ForeignKey("rec_model_versions.id", ondelete="CASCADE"), primary_key=True)
    family: Mapped[str] = mapped_column(String(10), primary_key=True)        # lexical | semantic
    query_side: Mapped[str] = mapped_column(String(8), primary_key=True)     # course (khóa đã học) | profile (hồ sơ)
    query_chunk: Mapped[str] = mapped_column(String(12), primary_key=True)
    doc_chunk: Mapped[str] = mapped_column(String(12), primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)       # thứ tự đặc trưng khi học hồi quy
    aggregation: Mapped[str | None] = mapped_column(String(6))                # tong | max (ô lịch sử); NULL (ô hồ sơ)
    coef: Mapped[float] = mapped_column(Float, nullable=False)
    fill_value: Mapped[float | None] = mapped_column(Float)                    # ô hồ sơ: giá trị cho ô thiếu dữ liệu
    __table_args__ = (CheckConstraint("family IN ('lexical', 'semantic')", name="ck_fusion_family"),
                      CheckConstraint("query_side IN ('course', 'profile')", name="ck_fusion_side"),
                      CheckConstraint("(query_side = 'course') = (aggregation IS NOT NULL)", name="ck_fusion_agg"),
                      CheckConstraint(_in("doc_chunk", COURSE_CHUNK_KEYS), name="ck_fusion_doc_chunk"))


# ====================================================================== chỉ mục cho khóa ngoại (kiểm tra DB 07/12/2026)
# PostgreSQL không tự tạo chỉ mục cho cột khóa ngoại: thiếu chỉ mục → xóa / sửa dòng cha phải quét toàn bảng con.
FK_INDEXES = (
    Index("ix_saved_courses_course", SavedCourse.course_id),
    Index("ix_activity_logs_course", ActivityLog.course_id),
    Index("ix_recitems_course", RecommendationItem.course_id),
    Index("ix_learner_profiles_soc_major", LearnerProfile.career_soc_major),
    Index("ix_onet_occupations_major", OnetOccupation.soc_major),
    Index("ix_taxonomy_aliases_cip", TaxonomyAlias.cip_code),
    Index("ix_taxonomy_aliases_onet", TaxonomyAlias.onet_code),
    Index("ix_taxonomy_aliases_major", TaxonomyAlias.soc_major),
    Index("ix_rec_model_versions_em", RecModelVersion.embedding_model_id),
    Index("ix_lpce_model", LearnerProfileChunkEmbedding.model_id),
    # trước đây chỉ tạo trong scripts/migrate_taxonomy.py, migrate_hybrid.py → nay khai báo để init_db / schema.sql đủ
    Index("ix_learner_profiles_cip", LearnerProfile.field_cip_code),
    Index("ix_learner_profiles_onet", LearnerProfile.career_onet_code),
    Index("ix_course_chunks_key", CourseChunk.chunk_key),
    Index("ix_cce_model", CourseChunkEmbedding.model_id),
    Index("ix_ccl_version", CourseChunkLexical.model_version_id),
)
