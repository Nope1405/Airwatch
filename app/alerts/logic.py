"""Logic cảnh báo, thuần (không I/O) để unit test dễ (decisions.md D17).

Gửi cảnh báo cho một đăng ký khi đủ cả 4 điều kiện:
1. Dữ liệu mới: giờ quan trắc mới nhất không cũ hơn FRESHNESS_LIMIT.
2. AQI mới nhất VƯỢT ngưỡng (> ngưỡng).
3. Không trong giờ yên tĩnh (giờ Việt Nam). Trong giờ yên tĩnh thì hoãn, không ghi gì,
   nên hết giờ yên tĩnh mà AQI vẫn cao thì lần chạy sau sẽ gửi.
4. Chống lặp: chưa từng gửi, hoặc từ lần gửi trước AQI đã xuống <= ngưỡng ít nhất một giờ
   rồi mới vượt lại.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

FRESHNESS_LIMIT = timedelta(hours=3)
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


class Reason(StrEnum):
    SEND = "send"
    NO_DATA = "no_data"
    STALE = "stale"
    BELOW_THRESHOLD = "below_threshold"
    QUIET_HOURS = "quiet_hours"
    ALREADY_ALERTED = "already_alerted"


@dataclass(frozen=True)
class Decision:
    reason: Reason

    @property
    def send(self) -> bool:
        return self.reason is Reason.SEND


def in_quiet_hours(now: datetime, start_hour: int, end_hour: int) -> bool:
    """Giờ yên tĩnh [start, end) theo giờ Việt Nam, có thể qua nửa đêm (22 -> 6).

    start == end nghĩa là tắt giờ yên tĩnh.
    """
    if start_hour == end_hour:
        return False
    hour = now.astimezone(VN_TZ).hour
    if start_hour < end_hour:
        return start_hour <= hour < end_hour
    return hour >= start_hour or hour < end_hour


def decide(
    *,
    threshold: int,
    quiet_start_hour: int,
    quiet_end_hour: int,
    latest_aqi: float | None,
    latest_observed_at: datetime | None,
    last_alert_observed_at: datetime | None,
    aqi_since_last_alert: Iterable[float],
    now: datetime,
) -> Decision:
    """`aqi_since_last_alert`: các giá trị AQI của những giờ SAU giờ đã cảnh báo lần trước."""
    if latest_aqi is None or latest_observed_at is None:
        return Decision(Reason.NO_DATA)
    if now - latest_observed_at > FRESHNESS_LIMIT:
        return Decision(Reason.STALE)
    if latest_aqi <= threshold:
        return Decision(Reason.BELOW_THRESHOLD)
    if in_quiet_hours(now, quiet_start_hour, quiet_end_hour):
        return Decision(Reason.QUIET_HOURS)
    if last_alert_observed_at is not None:
        if latest_observed_at <= last_alert_observed_at:
            return Decision(Reason.ALREADY_ALERTED)
        if not any(aqi <= threshold for aqi in aqi_since_last_alert):
            return Decision(Reason.ALREADY_ALERTED)
    return Decision(Reason.SEND)


def format_alert(
    *,
    province_name: str,
    aqi: float,
    category_name: str,
    pm2_5: float | None,
    observed_at: datetime,
    advice: str,
    threshold: int,
) -> str:
    """Tin nhắn cảnh báo (Telegram, parse_mode HTML)."""
    local = observed_at.astimezone(VN_TZ)
    pm = f"PM2.5 {pm2_5:.0f} µg/m³ · " if pm2_5 is not None else ""
    return (
        f"⚠️ <b>{province_name}</b>: AQI <b>{aqi:.0f}</b> ({category_name})\n"
        f"{pm}{local:%H:%M %d/%m}\n\n"
        f"{advice}\n\n"
        f"Ngưỡng của bạn: {threshold}. Đổi bằng /threshold, huỷ bằng /unsubscribe.\n"
        "<i>Dữ liệu: Open-Meteo.com (mô hình CAMS, ước tính theo vùng)</i>"
    )
