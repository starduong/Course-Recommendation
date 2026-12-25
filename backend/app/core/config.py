from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from pydantic import Field, field_validator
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
    # Số luồng OpenBLAS cho MỖI phép nhân ma trận NumPy / SciPy (0 = để mặc định = số luồng CPU). 1 luồng: nhiều request
    # gợi ý chạy song song không giành CPU của nhau (8 đồng thời: 0,52 → 5,92 req/s, đo 25/12/2026). Không ảnh hưởng torch.
    blas_threads: int = 1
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
