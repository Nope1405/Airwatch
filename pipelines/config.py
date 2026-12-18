"""Cấu hình đọc từ .env. Đổi máy (local -> Docker -> AWS) chỉ cần đổi .env, không sửa code."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database: tách từng thành phần vì dbt (profiles.yml) cần riêng host/user/password
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "airwatch"
    postgres_password: str = ""
    dwh_db: str = "airwatch_dwh"
    app_db: str = "airwatch_app"
    test_db: str = "airwatch_test"

    # dbt (venv riêng, decisions.md D7). Để trống = tự tìm trong .venv-dbt rồi PATH.
    dbt_executable: str = ""

    # Data lake: đường dẫn local (tương đối so với gốc repo) hoặc URL như s3://lake
    lake_path: str = "./data/lake"
    # Object storage khi LAKE_PATH=s3://... (MinIO trong Docker, hoặc S3). Để trống endpoint
    # = AWS S3 thật. Tên biến AWS_* là tên chuẩn mà boto/s3fs cũng hiểu.
    s3_endpoint_url: str = ""
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_region: str = "us-east-1"
    locations_csv: Path = PROJECT_ROOT / "dbt" / "airwatch" / "seeds" / "locations.csv"

    # Lưu trữ luôn là UTC; múi giờ này chỉ dùng khi hiển thị (decisions.md D1)
    display_timezone: str = "Asia/Ho_Chi_Minh"

    # Gọi API
    http_timeout_seconds: float = 60
    http_max_retries: int = 5
    requests_per_second: float = 2

    # Nguồn và mô hình (decisions.md D10)
    air_quality_domain: str = "cams_global"
    forecast_model: str = "ecmwf_ifs"
    archive_model: str = "era5"

    # GĐ 3
    telegram_bot_token: str = ""

    def db_url(self, database: str) -> str:
        """URL SQLAlchemy; mật khẩu được mã hoá đúng nếu có ký tự đặc biệt."""
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password or None,
            host=self.postgres_host,
            port=self.postgres_port,
            database=database,
        ).render_as_string(hide_password=False)

    @property
    def dwh_url(self) -> str:
        return self.db_url(self.dwh_db)

    @property
    def app_db_url(self) -> str:
        return self.db_url(self.app_db)

    @property
    def test_db_url(self) -> str:
        return self.db_url(self.test_db)

    def dbt_env(self) -> dict[str, str]:
        """Biến môi trường mà dbt/airwatch/profiles.yml đọc."""
        return {
            "POSTGRES_HOST": self.postgres_host,
            "POSTGRES_PORT": str(self.postgres_port),
            "POSTGRES_USER": self.postgres_user,
            "POSTGRES_PASSWORD": self.postgres_password,
            "DWH_DB": self.dwh_db,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
