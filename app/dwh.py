"""Truy vấn chỉ đọc vào schema marts của airwatch_dwh (dùng chung cho API, bot, job cảnh báo)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Engine, text

from app.db import dwh_engine


class Dwh:
    def __init__(self, engine: Engine | None = None):
        self.engine = engine or dwh_engine()

    def _all(self, sql: str, **params: Any) -> list[dict[str, Any]]:
        with self.engine.connect() as conn:
            return [dict(r._mapping) for r in conn.execute(text(sql), params)]

    def locations(self) -> list[dict[str, Any]]:
        return self._all("""
            select location_id, province_name, admin_center, region, latitude, longitude
            from marts.dim_location order by region, province_name""")

    def location_ids(self) -> set[str]:
        return {r["location_id"] for r in self.locations()}

    def latest(self, location_id: str | None = None) -> list[dict[str, Any]]:
        return self._all("""
            select location_id, province_name, region, observed_at, us_aqi, pm2_5, pm10,
                   category_name, color_hex, advice, fetched_at
            from marts.mart_latest_aqi
            where cast(:loc as text) is null or location_id = :loc
            order by us_aqi desc""", loc=location_id)

    def history(self, location_id: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
        return self._all("""
            select observed_at, us_aqi, pm2_5, pm10, ozone, no2, so2, co
            from marts.fct_air_quality_hourly
            where location_id = :loc and observed_at >= :start and observed_at < :end
              and observed_at <= now()
            order by observed_at""", loc=location_id, start=start, end=end)

    def forecast(self, location_id: str, hours: int = 120) -> list[dict[str, Any]]:
        return self._all("""
            select observed_at, us_aqi, pm2_5, category_name
            from marts.mart_aqi_forecast
            where location_id = :loc and observed_at <= now() + make_interval(hours => :hours)
            order by observed_at""", loc=location_id, hours=hours)

    def rankings(self, days: int) -> list[dict[str, Any]]:
        """AQI trung bình theo ngày của `days` ngày đã qua (không tính hôm nay, giờ Việt Nam)."""
        return self._all("""
            with today as (select (now() at time zone 'Asia/Ho_Chi_Minh')::date as d)
            select m.location_id, m.province_name, m.region,
                   round(avg(m.avg_aqi), 1) as avg_aqi,
                   max(m.max_aqi) as max_aqi,
                   sum(m.hours_over_threshold) as hours_over_100,
                   rank() over (order by avg(m.avg_aqi) desc) as rank
            from marts.mart_daily_aqi m, today
            where m.date_day < today.d and m.date_day >= today.d - :days
            group by 1, 2, 3
            order by rank""", days=days)

    def recent_aqi(self, location_ids: list[str], since: datetime) -> list[dict[str, Any]]:
        """Các giờ đã qua kể từ `since` (cho job cảnh báo xác định 'vừa vượt ngưỡng lại')."""
        if not location_ids:
            return []
        return self._all("""
            select location_id, observed_at, us_aqi
            from marts.fct_air_quality_hourly
            where location_id = any(:locs) and observed_at >= :since and observed_at <= now()
              and us_aqi is not null
            order by location_id, observed_at""", locs=location_ids, since=since)
