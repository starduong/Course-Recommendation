"""Pydantic schemas – validation dữ liệu vào/ra của REST API."""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth & user
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        if not (re.search(r"[A-Za-z]", v) and re.search(r"\d", v)):
            raise ValueError("Mật khẩu phải có cả chữ và số")
        return v

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        return " ".join(v.split())


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class DemoLoginIn(BaseModel):
    user_id: int


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    is_dataset_user: bool
    dataset_user_id: int | None
    created_at: datetime
    last_login_at: datetime | None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class UserUpdateIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


# ---------------------------------------------------------------- profile
class ProfileIn(BaseModel):
    """Ngành / mục tiêu nghề bị ràng buộc theo danh mục (docs/TAXONOMY.md):
    - gửi mã đã chọn: field_isced_code (ISCED-F 2013, 4 số, ≠ 9999), career_onet_code (O*NET-SOC 2019) hoặc chỉ
      career_soc_major (nhóm nghề lớn); field_of_study / career_goal được máy chủ đặt bằng TÊN CHUẨN của mã;
    - chỉ gửi chữ (field_of_study / career_goal): chấp nhận khi khớp tất định (quy ước, trùng tên, bảng tra),
      ngược lại trả 422 `taxonomy_unresolved` kèm danh sách ứng viên;
    - chữ cũ ngoài danh mục (legacy_text) không được giữ: gửi lại đúng chữ đó cũng trả 422 – phải chọn lại hoặc để trống.
    """
    field_of_study: str | None = Field(default=None, max_length=255)
    field_isced_code: str | None = Field(default=None, pattern=r"^\d{4}$")
    field_input: str | None = Field(default=None, max_length=255)        # chữ người học gõ trước khi chọn
    field_match: str | None = Field(default=None, max_length=20)         # lexical | semantic | browse (gợi ý của client)
    interests: list[str] = Field(default_factory=list, max_length=30)
    career_goal: str | None = Field(default=None, max_length=255)
    career_onet_code: str | None = Field(default=None, pattern=r"^\d{2}-\d{4}\.\d{2}$")
    career_soc_major: str | None = Field(default=None, pattern=r"^\d{2}-0000$")
    career_input: str | None = Field(default=None, max_length=255)
    career_match: str | None = Field(default=None, max_length=20)
    learning_history_note: str | None = Field(default=None, max_length=4000)
    onboarding_completed: bool | None = None

    @field_validator("interests")
    @classmethod
    def clean_list(cls, v: list[str]) -> list[str]:
        out, seen = [], set()
        for x in v:
            x = " ".join(x.replace(";", ",").split())
            if x and x.lower() not in seen:
                seen.add(x.lower())
                out.append(x[:150])
        return out


class ProfileOut(BaseModel):
    field_of_study: str | None
    taxonomy: dict
    interests: list[str]
    career_goal: str | None
    learning_history_note: str | None
    knowledge: dict
    onboarding_completed: bool
    profile_text: str | None
    has_vector: bool
    vector_model: str | None
    vector_dim: int | None
    vector_updated_at: datetime | None
    completeness: int
    missing_fields: list[str]
    updated_at: datetime | None


# ---------------------------------------------------------------- course
class CourseCard(ORM):
    id: int
    course_key: str
    slug: str
    title: str
    description: str | None
    level: str | None
    domain: str | None
    subdomain: str | None
    specialization: str | None
    series: str | None
    series_order: int | None
    partner: str | None
    duration_hours: float | None
    rating: float | None
    rating_count: int | None
    enrollment_count: int | None
    learners_in_data: int
    skills: list[str] = []
    is_saved: bool = False
    status: str | None = None


class CourseDetail(CourseCard):
    content: str | None
    n_modules: int | None
    n_lessons: int | None
    learning_objectives: str | None
    required_skills: list[str]
    recommended_background: str | None
    prerequisite_raw: str | None
    prerequisite_source: str | None
    instructors: str | None
    language: str | None
    review_count: int | None
    in_specialization: bool
    is_active: bool
    rating_user: int | None = None
    predecessor: CourseCard | None = None
    series_courses: list[CourseCard] = []
    similar: list[dict] = []


class Page(BaseModel):
    items: list
    total: int
    page: int
    page_size: int
    pages: int


# ---------------------------------------------------------------- interactions
class EnrollIn(BaseModel):
    course_id: int
    status: Literal["in_progress", "completed"] = "in_progress"  # đăng ký / học lại luôn là "đã học"
    rating: int | None = Field(default=None, ge=1, le=5)
    interaction_date: date | None = None

    @field_validator("interaction_date")
    @classmethod
    def not_future(cls, v: date | None) -> date | None:
        if v and v > date.today():
            raise ValueError("Ngày không được ở tương lai")
        return v


class EnrollUpdateIn(BaseModel):
    # not_learned: đánh dấu "chưa học" mà không xóa bản ghi (dùng được cho cả lịch sử gốc của bộ dữ liệu)
    status: Literal["in_progress", "completed", "not_learned"] | None = None
    rating: int | None = Field(default=None, ge=1, le=5)


# ---------------------------------------------------------------- admin
class AdminUserUpdate(BaseModel):
    role: Literal["user", "admin"] | None = None
    is_active: bool | None = None


class AdminCourseUpdate(BaseModel):
    is_active: bool
