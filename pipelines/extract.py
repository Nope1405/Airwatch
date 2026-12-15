"""Extract: gọi Open-Meteo, ghi JSON nguyên trạng vào bronze. Không sửa dữ liệu ở bước này."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import httpx

from pipelines.config import get_settings

AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

# docs/decisions.md D5
AIR_QUALITY_VARS = [
    "pm2_5",
    "pm10",
    "ozone",
    "nitrogen_dioxide",
    "sulphur_dioxide",
    "carbon_monoxide",
    "us_aqi",
]
WEATHER_VARS = [
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "wind_speed_10m",
    "wind_direction_10m",
]


@dataclass(frozen=True)
class Location:
    location_id: str
    province_name: str
    latitude: float
    longitude: float
    region: str


def load_locations(csv_path: Path | None = None) -> list[Location]:
    path = csv_path or get_settings().locations_csv
    with open(path, encoding="utf-8", newline="") as f:
        return [
            Location(
                location_id=row["location_id"],
                province_name=row["province_name"],
                latitude=float(row["latitude"]),
                longitude=float(row["longitude"]),
                region=row["region"],
            )
            for row in csv.DictReader(f)
        ]


def build_params(
    loc: Location,
    hourly_vars: list[str],
    start: date | None = None,
    end: date | None = None,
) -> dict[str, Any]:
    """Tham số chung. Lấy theo UTC (decisions.md D1)."""
    params: dict[str, Any] = {
        "latitude": loc.latitude,
        "longitude": loc.longitude,
        "hourly": ",".join(hourly_vars),
        "timezone": "UTC",
    }
    if start and end:
        params["start_date"] = start.isoformat()
        params["end_date"] = end.isoformat()
    return params


def fetch_json(client: httpx.Client, url: str, params: dict[str, Any]) -> dict[str, Any]:
    """Gọi API, trả JSON.

    TODO (GĐ 1):
      - retry với exponential backoff bằng tenacity (lỗi mạng, 429, 5xx; KHÔNG retry 4xx khác)
      - giới hạn tốc độ theo settings.requests_per_second
      - log url, location, thời gian phản hồi
    """
    raise NotImplementedError


def extract_air_quality(
    locations: list[Location],
    fetched_at: datetime,
    start: date | None = None,
    end: date | None = None,
) -> list[str]:
    """Gọi endpoint air quality cho từng tỉnh, ghi bronze, trả danh sách đường dẫn đã ghi.

    TODO (GĐ 1): với mỗi location -> build_params -> fetch_json ->
      gắn metadata {location_id, endpoint, fetched_at, params} vào payload ->
      storage.write_json(storage.bronze_path("air_quality", loc.location_id, fetched_at), payload)
    """
    raise NotImplementedError


def extract_weather(
    locations: list[Location],
    fetched_at: datetime,
    start: date | None = None,
    end: date | None = None,
    historical: bool = False,
) -> list[str]:
    """Như extract_air_quality nhưng cho thời tiết.

    historical=True -> ARCHIVE_URL (dùng cho backfill), ngược lại FORECAST_URL.
    """
    raise NotImplementedError
