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
class FieldChoiceIn(BaseModel):
    """Một ngành đã chọn: mã CIP 2020 (ưu tiên) hoặc chữ khớp tất định một mã."""
    code: str | None = Field(default=None, pattern=r"^\d{2}\.\d{4}$")
    text: str | None = Field(default=None, max_length=255)
    input: str | None = Field(default=None, max_length=255)      # chữ người học gõ trước khi chọn
    match: str | None = Field(default=None, max_length=20)       # lexical | semantic | browse (gợi ý của client)


class CareerChoiceIn(BaseModel):
    """Một mục tiêu nghề đã chọn: mã O*NET-SOC 2019 (ưu tiên) hoặc chữ khớp tất định một nghề."""
    code: str | None = Field(default=None, pattern=r"^\d{2}-\d{4}\.\d{2}$")
    text: str | None = Field(default=None, max_length=255)
    input: str | None = Field(default=None, max_length=255)
    match: str | None = Field(default=None, max_length=20)


class ProfileIn(BaseModel):
    """Ngành / mục tiêu nghề bị ràng buộc theo danh mục (docs/TAXONOMY.md):
    - gửi mã đã chọn: field_cip_code (CIP 2020, dạng 11.0701, mã chọn được), career_onet_code (O*NET-SOC 2019) hoặc chỉ
      career_soc_major (nhóm nghề lớn); field_of_study / career_goal được máy chủ đặt bằng TÊN CHUẨN của mã;
    - chỉ gửi chữ (field_of_study / career_goal): chấp nhận khi khớp tất định (quy ước, trùng tên, bảng tra),
      ngược lại trả 422 `taxonomy_unresolved` kèm danh sách ứng viên;
    - field_of_study / career_goal luôn là tên chuẩn của mã (CHECK ck_profile_field_coded / ck_profile_career_coded).

    Nhiều ngành / nhiều nghề (từ 23/12/2026): gửi `fields` / `careers` = DANH SÁCH ĐẦY ĐỦ theo thứ tự (tối đa 5 mỗi
    loại, phần tử đầu = ngành / nghề chính). Có `fields` thì các trường field_* đơn lẻ bị bỏ qua (tương tự `careers`);
    không gửi (null) thì các trường đơn lẻ vẫn dùng như cũ và hồ sơ còn đúng một ngành / một nghề. `[]` = xóa hết.
    """
    fields: list[FieldChoiceIn] | None = Field(default=None, max_length=5)
    careers: list[CareerChoiceIn] | None = Field(default=None, max_length=5)
    field_of_study: str | None = Field(default=None, max_length=255)
    field_cip_code: str | None = Field(default=None, pattern=r"^\d{2}\.\d{4}$")
    field_input: str | None = Field(default=None, max_length=255)        # chữ người học gõ trước khi chọn
    field_match: str | None = Field(default=None, max_length=20)         # lexical | semantic | browse (gợi ý của client)
    interests: list[str] = Field(default_factory=list, max_length=30)
    career_goal: str | None = Field(default=None, max_length=255)
    career_onet_code: str | None = Field(default=None, pattern=r"^\d{2}-\d{4}\.\d{2}$")
    career_soc_major: str | None = Field(default=None, pattern=r"^\d{2}-0000$")
    career_input: str | None = Field(default=None, max_length=255)
    career_match: str | None = Field(default=None, max_length=20)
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
    field_of_study: str | None                 # ngành chính (lựa chọn thứ nhất)
    fields_of_study: list[str]                 # mọi ngành đã chọn, theo thứ tự
    taxonomy: dict
    interests: list[str]
    career_goal: str | None                    # nghề chính (lựa chọn thứ nhất)
    career_goals: list[str]                    # mọi mục tiêu nghề đã chọn, theo thứ tự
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


class Page(BaseModel):
    items: list
    total: int
    page: int
    page_size: int
    pages: int


# ---------------------------------------------------------------- interactions
class EnrollIn(BaseModel):
    course_id: int
    status: Literal["completed"] = "completed"  # trạng thái "đã học" duy nhất của ứng dụng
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
    status: Literal["completed", "not_learned"] | None = None
    rating: int | None = Field(default=None, ge=1, le=5)


# ---------------------------------------------------------------- admin
class AdminUserUpdate(BaseModel):
    role: Literal["user", "admin"] | None = None
    is_active: bool | None = None


class AdminCourseUpdate(BaseModel):
    is_active: bool
