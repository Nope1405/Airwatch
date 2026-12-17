"""API AirWatch VN.

Chạy:  .\\.venv\\Scripts\\uvicorn app.api.main:app --reload
Tài liệu tương tác: http://localhost:8000/docs
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import repository
from app.db import get_app_session
from app.dwh import Dwh

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
ATTRIBUTION = "Dữ liệu: Open-Meteo.com (CC BY 4.0), mô hình CAMS Global ~45 km"

app = FastAPI(
    title="AirWatch VN API",
    version="0.3.0",
    description=f"Chất lượng không khí 34 tỉnh thành Việt Nam (US AQI). {ATTRIBUTION}.",
)


@lru_cache
def _dwh() -> Dwh:
    return Dwh()


def get_dwh() -> Dwh:
    return _dwh()


DwhDep = Annotated[Dwh, Depends(get_dwh)]
SessionDep = Annotated[Session, Depends(get_app_session)]


# ---------------------------------------------------------------- schema
class Location(BaseModel):
    location_id: str
    province_name: str
    admin_center: str
    region: str
    latitude: float
    longitude: float


class LatestAqi(BaseModel):
    location_id: str
    province_name: str
    region: str
    observed_at: datetime
    us_aqi: float
    pm2_5: float | None
    pm10: float | None
    category_name: str
    color_hex: str
    advice: str


class HourlyAqi(BaseModel):
    observed_at: datetime
    us_aqi: float | None
    pm2_5: float | None


class HistoryAqi(HourlyAqi):
    pm10: float | None
    ozone: float | None
    no2: float | None
    so2: float | None
    co: float | None


class ForecastAqi(HourlyAqi):
    category_name: str | None


class Ranking(BaseModel):
    rank: int
    location_id: str
    province_name: str
    region: str
    avg_aqi: float
    max_aqi: float | None
    hours_over_100: int


class SubscriptionIn(BaseModel):
    telegram_chat_id: int
    location_id: str
    aqi_threshold: int = Field(default=100, ge=0, le=500)
    display_name: str | None = None


class SubscriptionOut(BaseModel):
    id: int
    location_id: str
    aqi_threshold: int
    quiet_start_hour: int
    quiet_end_hour: int
    is_active: bool


# ---------------------------------------------------------------- helper
def _require_location(dwh: Dwh, location_id: str) -> None:
    if location_id not in dwh.location_ids():
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Không có location_id '{location_id}'")


def _start_of_day_vn(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=VN_TZ).astimezone(UTC)


# ---------------------------------------------------------------- endpoint
@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/docs")


@app.get("/health", tags=["Hệ thống"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/locations", response_model=list[Location], tags=["Địa điểm"])
def locations(dwh: DwhDep):
    return dwh.locations()


@app.get("/aqi/latest", response_model=list[LatestAqi], tags=["Chất lượng không khí"])
def aqi_latest(dwh: DwhDep, location_id: str | None = None):
    """Chỉ số mới nhất (giờ đã qua). Bỏ location_id để lấy cả 34 tỉnh, AQI cao trước."""
    if location_id:
        _require_location(dwh, location_id)
    return dwh.latest(location_id)


@app.get("/aqi/history", response_model=list[HistoryAqi], tags=["Chất lượng không khí"])
def aqi_history(
    dwh: DwhDep,
    location_id: str,
    from_: Annotated[date | None, Query(alias="from", description="Ngày đầu (giờ VN)")] = None,
    to: Annotated[date | None, Query(description="Ngày cuối, tính cả ngày này")] = None,
):
    """Theo giờ. Mặc định 7 ngày gần nhất; tối đa 366 ngày mỗi lần gọi."""
    _require_location(dwh, location_id)
    today = datetime.now(VN_TZ).date()
    to = to or today
    from_ = from_ or to - timedelta(days=6)
    if from_ > to:
        raise HTTPException(422, "'from' phải trước 'to'")
    if (to - from_).days > 366:
        raise HTTPException(422, "Tối đa 366 ngày mỗi lần gọi")
    return dwh.history(location_id, _start_of_day_vn(from_),
                       _start_of_day_vn(to + timedelta(days=1)))


@app.get("/aqi/forecast", response_model=list[ForecastAqi], tags=["Chất lượng không khí"])
def aqi_forecast(dwh: DwhDep, location_id: str,
                 hours: Annotated[int, Query(ge=1, le=120)] = 48):
    _require_location(dwh, location_id)
    return dwh.forecast(location_id, hours)


@app.get("/rankings", response_model=list[Ranking], tags=["Chất lượng không khí"])
def rankings(dwh: DwhDep, days: Annotated[int, Query(ge=1, le=365)] = 7):
    """Xếp hạng tỉnh theo AQI trung bình `days` ngày đã qua, ô nhiễm nhất trước."""
    return dwh.rankings(days)


@app.post("/subscriptions", response_model=SubscriptionOut,
          status_code=status.HTTP_201_CREATED, tags=["Đăng ký cảnh báo"])
def create_subscription(body: SubscriptionIn, session: SessionDep, dwh: DwhDep):
    _require_location(dwh, body.location_id)
    return repository.subscribe(session, body.telegram_chat_id, body.location_id,
                                body.aqi_threshold, body.display_name)


@app.delete("/subscriptions/{subscription_id}", status_code=status.HTTP_204_NO_CONTENT,
            tags=["Đăng ký cảnh báo"])
def delete_subscription(subscription_id: int, session: SessionDep) -> None:
    """Huỷ đăng ký (giữ bản ghi với is_active = false)."""
    if not repository.deactivate(session, subscription_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không có đăng ký đang bật với id này")
