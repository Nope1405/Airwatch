"""Cấu hình đọc từ .env. Đổi máy (local -> Docker -> AWS) chỉ cần đổi .env, không sửa code."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    dwh_url: str = "postgresql+psycopg://airwatch@localhost:5432/airwatch_dwh"
    app_db_url: str = "postgresql+psycopg://airwatch@localhost:5432/airwatch_app"
    test_db_url: str = "postgresql+psycopg://airwatch@localhost:5432/airwatch_test"

    # Data lake: đường dẫn local (tương đối so với gốc repo) hoặc URL như s3://lake
    lake_path: str = "./data/lake"
    locations_csv: Path = PROJECT_ROOT / "seeds" / "locations.csv"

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
