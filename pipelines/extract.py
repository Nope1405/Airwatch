"""Extract: gọi Open-Meteo, ghi JSON nguyên trạng vào bronze. Không sửa dữ liệu ở bước này.

Mỗi endpoint gọi MỘT request cho cả danh sách tỉnh (decisions.md D9), rồi tách phản hồi
ra thành một file bronze cho mỗi tỉnh, kèm metadata (fetched_at, tham số đã gọi).
"""

from __future__ import annotations

import csv
import logging
import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import httpx
from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from pipelines import storage
from pipelines.config import get_settings

log = logging.getLogger("airwatch.extract")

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

# Tên endpoint = tên thư mục bronze
AIR_QUALITY = "air_quality"
WEATHER_FORECAST = "weather_forecast"
WEATHER_ARCHIVE = "weather_archive"

# Cửa sổ lấy dữ liệu mỗi giờ (decisions.md D11)
HOURLY_WINDOWS: dict[str, dict[str, int]] = {
    AIR_QUALITY: {"past_days": 1, "forecast_days": 5},
    WEATHER_FORECAST: {"past_days": 7, "forecast_days": 3},
}

# Ô lưới trả về lệch xa hơn mức này => nghi phản hồi bị sai thứ tự (thực tế lệch <= ~7 km)
MAX_GRID_OFFSET_KM = 25.0

# Cho phép test thay thế để không phải chờ thật
_sleep: Callable[[float], None] = time.sleep
_last_request_at = 0.0


@dataclass(frozen=True)
class Location:
    location_id: str
    province_name: str
    latitude: float
    longitude: float
    region: str


@dataclass(frozen=True)
class Endpoint:
    name: str
    url: str
    variables: list[str]
    params: dict[str, Any] = field(default_factory=dict)


def get_endpoint(name: str) -> Endpoint:
    s = get_settings()
    common = {"timezone": "GMT", "cell_selection": "land"}  # D1: luôn lấy UTC
    if name == AIR_QUALITY:
        params = {**common, "domains": s.air_quality_domain}
        return Endpoint(name, AIR_QUALITY_URL, AIR_QUALITY_VARS, params)
    if name == WEATHER_FORECAST:
        return Endpoint(name, FORECAST_URL, WEATHER_VARS, {**common, "models": s.forecast_model})
    if name == WEATHER_ARCHIVE:
        return Endpoint(name, ARCHIVE_URL, WEATHER_VARS, {**common, "models": s.archive_model})
    raise ValueError(f"Endpoint không hợp lệ: {name}")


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


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Khoảng cách haversine."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(a))


def estimate_api_calls(n_locations: int, n_days: int, n_variables: int) -> float:
    """Số lượt Open-Meteo tính cho một request (quá 2 tuần hoặc quá 10 biến thì tính thêm)."""
    return n_locations * max(1.0, n_days / 14) * max(1.0, n_variables / 10)


# --------------------------------------------------------------------------- HTTP


def _is_retryable(exc: BaseException) -> bool:
    """Lỗi mạng, 429 (quá giới hạn) và 5xx thì thử lại.

    Lỗi 4xx khác là lỗi tham số: thử lại cũng vô ích.
    """
    if isinstance(exc, httpx.TransportError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code == 429 or code >= 500
    return False


def _log_retry(state: RetryCallState) -> None:
    exc = state.outcome.exception() if state.outcome else None
    wait = state.next_action.sleep if state.next_action else 0
    log.warning("Lỗi %r, thử lại lần %d sau %.0fs", exc, state.attempt_number + 1, wait)


def _throttle() -> None:
    """Giữ khoảng cách tối thiểu giữa hai request (REQUESTS_PER_SECOND)."""
    global _last_request_at
    min_interval = 1.0 / get_settings().requests_per_second
    wait = _last_request_at + min_interval - time.monotonic()
    if wait > 0:
        _sleep(wait)
    _last_request_at = time.monotonic()


def fetch_json(client: httpx.Client, url: str, params: dict[str, Any]) -> Any:
    """GET có retry với exponential backoff (1, 2, 4, ... tối đa 60 giây)."""
    retrying = Retrying(
        stop=stop_after_attempt(get_settings().http_max_retries),
        wait=wait_exponential(multiplier=1, min=1, max=60),
        retry=retry_if_exception(_is_retryable),
        before_sleep=_log_retry,
        sleep=_sleep,
        reraise=True,
    )
    for attempt in retrying:
        with attempt:
            _throttle()
            started = time.perf_counter()
            response = client.get(url, params=params)
            log.info(
                "GET %s -> %d (%.2fs, %d KB)",
                url,
                response.status_code,
                time.perf_counter() - started,
                len(response.content) // 1024,
            )
            if response.is_error:
                log.error("Phản hồi lỗi: %s", response.text[:300])
            response.raise_for_status()
            return response.json()
    raise AssertionError("không tới được đây")  # pragma: no cover


def fetch_locations(
    client: httpx.Client,
    endpoint: Endpoint,
    locations: list[Location],
    extra_params: dict[str, Any],
) -> list[dict[str, Any]]:
    """Một request cho mọi tỉnh; trả danh sách phản hồi cùng thứ tự với `locations`."""
    params = {
        **endpoint.params,
        "hourly": ",".join(endpoint.variables),
        "latitude": ",".join(str(loc.latitude) for loc in locations),
        "longitude": ",".join(str(loc.longitude) for loc in locations),
        **extra_params,
    }
    data = fetch_json(client, endpoint.url, params)
    results = data if isinstance(data, list) else [data]
    if len(results) != len(locations):
        raise ValueError(f"Gửi {len(locations)} toạ độ nhưng nhận {len(results)} phản hồi")

    for loc, res in zip(locations, results, strict=True):
        offset = distance_km(loc.latitude, loc.longitude, res["latitude"], res["longitude"])
        if offset > MAX_GRID_OFFSET_KM:
            raise ValueError(
                f"{loc.location_id}: ô lưới lệch {offset:.0f} km, nghi phản hồi sai thứ tự"
            )
    return results


# --------------------------------------------------------------------------- Bronze


def extract(
    endpoint_name: str,
    locations: list[Location],
    fetched_at: datetime,
    *,
    start: date | None = None,
    end: date | None = None,
    extra_params: dict[str, Any] | None = None,
    client: httpx.Client | None = None,
    tag: str | None = None,
) -> list[str]:
    """Gọi endpoint cho mọi tỉnh, ghi mỗi tỉnh một file bronze, trả danh sách đường dẫn."""
    endpoint = get_endpoint(endpoint_name)
    params = dict(extra_params or {})
    if start and end:
        params["start_date"], params["end_date"] = start.isoformat(), end.isoformat()

    own_client = client is None
    client = client or httpx.Client(timeout=get_settings().http_timeout_seconds)
    try:
        results = fetch_locations(client, endpoint, locations, params)
    finally:
        if own_client:
            client.close()

    paths = []
    for loc, response in zip(locations, results, strict=True):
        payload = {
            "metadata": {
                "endpoint": endpoint.name,
                "location_id": loc.location_id,
                "fetched_at": fetched_at.isoformat(),
                "url": endpoint.url,
                "params": {
                    **endpoint.params,
                    **params,
                    "hourly": ",".join(endpoint.variables),
                    "latitude": loc.latitude,
                    "longitude": loc.longitude,
                },
            },
            "response": response,
        }
        path = storage.bronze_path(endpoint.name, loc.location_id, fetched_at, tag=tag)
        paths.append(storage.write_json(path, payload))
    log.info("%s: đã ghi %d file bronze", endpoint.name, len(paths))
    return paths


def extract_hourly(
    locations: list[Location], fetched_at: datetime, client: httpx.Client | None = None
) -> list[str]:
    """Lần chạy theo giờ: không khí + thời tiết dự báo (decisions.md D11)."""
    paths: list[str] = []
    for name, window in HOURLY_WINDOWS.items():
        paths += extract(name, locations, fetched_at, extra_params=window, client=client)
    return paths
