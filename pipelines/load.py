"""Load: upsert silver vào schema staging của airwatch_dwh."""

from __future__ import annotations

import polars as pl


def get_engine():
    """TODO (GĐ 2): sqlalchemy.create_engine(get_settings().dwh_url)."""
    raise NotImplementedError


def ensure_staging_tables() -> None:
    """TODO (GĐ 2): CREATE SCHEMA IF NOT EXISTS staging; tạo bảng
    staging.stg_air_quality_hourly / stg_weather_hourly với PRIMARY KEY (location_id, observed_at).
    """
    raise NotImplementedError


def upsert(df: pl.DataFrame, table: str, key_columns: list[str]) -> int:
    """INSERT ... ON CONFLICT (key) DO UPDATE. Trả số dòng đã ghi.

    Sau khi nạp: đối soát số dòng silver và staging (docs/architecture.md, data quality).
    TODO (GĐ 2)
    """
    raise NotImplementedError
