"""Transform: bronze (JSON) -> silver (Parquet, bảng dài).

Mỗi (location_id, observed_at) một dòng.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import polars as pl

# Hợp đồng dữ liệu của silver. Thay đổi schema -> ghi vào docs/decisions.md.
SILVER_AIR_QUALITY_SCHEMA: dict[str, pl.DataType] = {
    "location_id": pl.String(),
    "observed_at": pl.Datetime("us", "UTC"),
    "pm2_5": pl.Float64(),
    "pm10": pl.Float64(),
    "ozone": pl.Float64(),
    "nitrogen_dioxide": pl.Float64(),
    "sulphur_dioxide": pl.Float64(),
    "carbon_monoxide": pl.Float64(),
    "us_aqi": pl.Float64(),
    "fetched_at": pl.Datetime("us", "UTC"),
}

SILVER_WEATHER_SCHEMA: dict[str, pl.DataType] = {
    "location_id": pl.String(),
    "observed_at": pl.Datetime("us", "UTC"),
    "temperature_2m": pl.Float64(),
    "relative_humidity_2m": pl.Float64(),
    "precipitation": pl.Float64(),
    "wind_speed_10m": pl.Float64(),
    "wind_direction_10m": pl.Float64(),
    "fetched_at": pl.Datetime("us", "UTC"),
}

KEY_COLUMNS = ["location_id", "observed_at"]


def hourly_payload_to_frame(
    payload: dict[str, Any], location_id: str, fetched_at: datetime
) -> pl.DataFrame:
    """'Duỗi' payload["hourly"] (các mảng song song) thành bảng dài.

    TODO (GĐ 1): pl.DataFrame(payload["hourly"]) -> đổi 'time' thành observed_at (UTC) ->
      thêm location_id, fetched_at -> ép kiểu theo schema -> bỏ giá trị âm/không hợp lệ.
    Viết test bằng file JSON mẫu trong pipelines/tests/fixtures/.
    """
    raise NotImplementedError


def keep_latest(df: pl.DataFrame) -> pl.DataFrame:
    """Mỗi (location_id, observed_at) chỉ giữ dòng có fetched_at mới nhất.

    TODO (GĐ 1): sort theo fetched_at rồi unique(subset=KEY_COLUMNS, keep="last").
    """
    raise NotImplementedError


def bronze_to_silver(dataset: str, day: date) -> pl.DataFrame:
    """Đọc mọi file bronze liên quan tới ngày `day`, ghi đè partition silver của ngày đó.

    Ghi đè cả partition => chạy lại bao nhiêu lần cũng cho cùng kết quả (idempotent).
    TODO (GĐ 1)
    """
    raise NotImplementedError
