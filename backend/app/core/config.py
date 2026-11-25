from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "CourseRec AI"
    env: str = "development"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- PostgreSQL + pgvector
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "courserec"
    db_user: str = "postgres"
    db_password: str | None = None
    database_url: str | None = None  # nếu đặt (postgresql+psycopg://...), ghi đè các trường db_* ở trên

    # --- Bảo mật
    jwt_secret: str = Field(default="change-me", min_length=8)
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 8

    # --- AI engine
    artifacts_dir: Path = BACKEND_DIR / "artifacts"
    data_dir: Path = BACKEND_DIR.parents[1] / "data_Final"
    preload_model: bool = True
    hf_offline: bool = True

    # --- Tài khoản khởi tạo
    admin_email: str = "admin@courserec.local"
    admin_password: str = "Admin@123"
    demo_password: str = "Demo@123"

    # --- Kiểm thử thủ công: khóa học cuối cùng đã học được chuyển sang "chưa học" (scripts/manual_rec_test.py).
    # Chỉ là ID tham chiếu (users.id, courses.id) – không chứa thông tin nhạy cảm. Không hardcode trong mã nguồn.
    recommendation_test_enabled: bool = False
    recommendation_test_top_n: int = 10
    test_user_1_id: int | None = None
    test_user_1_course_id: int | None = None
    test_user_2_id: int | None = None
    test_user_2_course_id: int | None = None
    test_user_3_id: int | None = None
    test_user_3_course_id: int | None = None

    # --- Giải thích bằng LLM (Gemini) – chỉ là tầng DIỄN ĐẠT LẠI dữ kiện engine đã tính; không ảnh hưởng điểm/xếp hạng.
    # Xem docs/LLM_EXPLANATION_PLAN.md. Thiếu API key hoặc tắt cờ → luôn dùng câu mẫu (template).
    llm_explain_enabled: bool = True
    gemini_api_key: SecretStr | None = None
    # Flash-Lite: nhanh, rẻ, quota gói miễn phí cao nhất trong dòng Gemini (Flash thường chỉ ~20 request/ngày).
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_model: str | None = "gemini-3.1-flash-lite"  # quota tách riêng; dùng khi model chính 429/503
    llm_timeout_s: float = Field(default=10.0, ge=10)    # timeout một lời gọi (API Gemini: tối thiểu 10 s)
    llm_deadline_s: float = Field(default=12.0, gt=0)    # request chờ tối đa; quá hạn → "pending", sinh tiếp ở nền
    llm_batch_size: int = Field(default=5, ge=1, le=10)  # số khóa / một lời gọi
    llm_rpm: int = Field(default=10, ge=1)               # giới hạn request/phút tự đặt cho MỖI model (dưới quota free)
    llm_temperature: float = Field(default=0.4, ge=0, le=1)
    llm_prompt_version: str = "v2"                       # đổi prompt → đổi phiên bản → cache cũ tự hết hiệu lực
    llm_breaker_failures: int = Field(default=3, ge=1)   # số lỗi liên tiếp để ngắt model
    llm_breaker_cooldown_s: float = Field(default=60.0, gt=0)

    @field_validator("gemini_api_key", "gemini_fallback_model", mode="before")
    @classmethod
    def _empty_str_none(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @property
    def llm_ready(self) -> bool:
        return bool(self.llm_explain_enabled and self.gemini_api_key and self.gemini_api_key.get_secret_value())

    @field_validator("test_user_1_id", "test_user_1_course_id", "test_user_2_id", "test_user_2_course_id",
                     "test_user_3_id", "test_user_3_course_id", mode="before")
    @classmethod
    def _empty_none(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @property
    def manual_test_cases(self) -> list[tuple[int, int, int]]:
        """[(số thứ tự, user_id, course_id)] của các test case đã cấu hình đủ cả hai ID."""
        out = []
        for n in (1, 2, 3):
            u, c = getattr(self, f"test_user_{n}_id"), getattr(self, f"test_user_{n}_course_id")
            if u is not None and c is not None:
                out.append((n, int(u), int(c)))
        return out

    @field_validator("artifacts_dir", "data_dir")
    @classmethod
    def _abs(cls, v: Path) -> Path:
        return v if v.is_absolute() else (BACKEND_DIR / v).resolve()

    def sqlalchemy_url(self, database: str | None = None) -> URL | str:
        """URL kết nối PostgreSQL qua driver psycopg 3. `database` dùng để kết nối DB khác (vd. 'postgres' khi tạo DB)."""
        if self.database_url and database is None:
            return self.database_url
        return URL.create("postgresql+psycopg", username=self.db_user, password=self.db_password,
                          host=self.db_host, port=self.db_port, database=database or self.db_name)

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
