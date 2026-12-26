"""Pydantic schemas – validation dữ liệu vào/ra của REST API."""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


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
    match: str | None = Field(default=None, max_length=20)       # lexical | browse (gợi ý của client)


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
    field_match: str | None = Field(default=None, max_length=20)         # lexical | browse (gợi ý của client)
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
    corrected_q: str | None = None      # /api/courses: từ khóa đã sửa lỗi gõ khi từ gốc không ra kết quả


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


class AdminUserCreate(RegisterIn):
    """Quản trị viên tạo tài khoản web (cùng ràng buộc email / mật khẩu / họ tên như đăng ký)."""
    role: Literal["user", "admin"] = "user"


def _clean_text(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    return v or None


def _clean_list(v: list[str], max_len: int) -> list[str]:
    """Bỏ khoảng trắng thừa, mục rỗng, mục trùng (không phân biệt hoa thường); không cho ';' vì DB lưu dạng 'a; b'."""
    out, seen = [], set()
    for x in v:
        x = " ".join(str(x).split())
        if not x:
            continue
        if ";" in x:
            raise ValueError("Mỗi mục không được chứa dấu ';'")
        if len(x) > max_len:
            raise ValueError(f"Mỗi mục tối đa {max_len} ký tự")
        if x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out


class AdminCourseCreate(BaseModel):
    """Khóa học mới do quản trị viên thêm. 6 trường văn bản (tên, kỹ năng đạt được, mục tiêu, kỹ năng đầu vào, mô tả,
    nội dung) chính là 6 chunk của mô hình gợi ý; lĩnh vực / cấp độ / chuỗi dùng cho bộ lọc và luật chuỗi."""
    title: str = Field(min_length=3, max_length=300)
    description: str = Field(min_length=20, max_length=20000)
    learning_objectives: str | None = Field(default=None, max_length=20000)
    content: str | None = Field(default=None, max_length=50000)
    skills: list[str] = Field(default_factory=list, max_length=40)
    required_skills: list[str] = Field(default_factory=list, max_length=40)
    level: Literal["BEGINNER", "INTERMEDIATE", "ADVANCED", "MIXED"]
    domains: list[str] = Field(default_factory=list, max_length=5)
    subdomains: list[str] = Field(default_factory=list, max_length=8)
    partner: str | None = Field(default=None, max_length=300)
    instructors: str | None = Field(default=None, max_length=1000)
    language: str = Field(default="en", min_length=2, max_length=10)
    duration_hours: float | None = Field(default=None, gt=0, le=1000)
    n_modules: int | None = Field(default=None, ge=1, le=500)
    series: str | None = Field(default=None, max_length=300)
    series_order: int | None = Field(default=None, ge=1, le=50)
    is_active: bool = True

    @field_validator("title", "description", "learning_objectives", "content", "partner", "instructors", "series")
    @classmethod
    def strip_text(cls, v: str | None) -> str | None:
        return _clean_text(v)

    @field_validator("skills", "required_skills")
    @classmethod
    def clean_skills(cls, v: list[str]) -> list[str]:
        return _clean_list(v, 200)

    @field_validator("domains", "subdomains")
    @classmethod
    def clean_categories(cls, v: list[str]) -> list[str]:
        return _clean_list(v, 150)

    @model_validator(mode="after")
    def series_pair(self) -> "AdminCourseCreate":
        if self.series_order is not None and not self.series:
            raise ValueError("Thứ tự trong chuỗi chỉ dùng khi có tên chuỗi")
        if self.series and self.series_order is None:
            raise ValueError("Khóa thuộc chuỗi phải có thứ tự trong chuỗi")
        if self.title is None or len(self.title) < 3:
            raise ValueError("Tên khóa học tối thiểu 3 ký tự")
        if self.description is None or len(self.description) < 20:
            raise ValueError("Mô tả khóa học tối thiểu 20 ký tự")
        return self
