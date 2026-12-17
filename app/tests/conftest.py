"""Fixture cho test tích hợp với PostgreSQL thật (database TEST_DB trong .env)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.db import make_engine
from pipelines.config import PROJECT_ROOT, get_settings
from pipelines.testing import db_unavailable

NOW = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)


@pytest.fixture(scope="session")
def test_engine() -> Engine:
    settings = get_settings()
    if not settings.postgres_password:
        db_unavailable("chưa có POSTGRES_PASSWORD trong .env")
    engine = make_engine(settings.test_db_url)
    try:
        with engine.connect():
            pass
    except Exception as exc:  # noqa: BLE001
        db_unavailable(f"không kết nối được {settings.test_db}: {exc}")
    yield engine
    engine.dispose()


@pytest.fixture
def app_db(test_engine) -> Engine:
    """Bảng app mới tinh: downgrade về base rồi upgrade head (thử luôn cả migration)."""
    cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    cfg.attributes["url"] = get_settings().test_db_url
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    return test_engine


@pytest.fixture
def session(app_db) -> Session:
    with Session(app_db, expire_on_commit=False) as s:
        yield s


MARTS_DDL = """
drop schema if exists marts cascade;
create schema marts;
create table marts.dim_location (location_id text, province_name text, admin_center text,
    region text, latitude double precision, longitude double precision);
create table marts.mart_latest_aqi (location_id text, province_name text, region text,
    observed_at timestamptz, us_aqi double precision, pm2_5 double precision,
    pm10 double precision, category_name text, color_hex text, advice text,
    fetched_at timestamptz);
create table marts.fct_air_quality_hourly (location_id text, observed_at timestamptz,
    us_aqi double precision, pm2_5 double precision, pm10 double precision,
    ozone double precision, no2 double precision, so2 double precision, co double precision);
create table marts.mart_aqi_forecast (location_id text, observed_at timestamptz,
    us_aqi double precision, pm2_5 double precision, category_name text);
create table marts.mart_daily_aqi (location_id text, province_name text, region text,
    date_day date, avg_aqi numeric, max_aqi double precision, hours_over_threshold bigint);
"""


@pytest.fixture
def marts(test_engine) -> Engine:
    """Bản thu nhỏ của schema marts (2 tỉnh) trong database test."""
    today_vn = (NOW + timedelta(hours=7)).date()
    with test_engine.begin() as conn:
        conn.execute(text(MARTS_DDL))
        conn.execute(text("""
            insert into marts.dim_location values
              ('ha_noi', 'Thành phố Hà Nội', 'Hoàn Kiếm', 'Bac', 21.03, 105.85),
              ('ho_chi_minh', 'Thành phố Hồ Chí Minh', 'Quận 1', 'Nam', 10.78, 106.70)"""))
        conn.execute(text("""
            insert into marts.mart_latest_aqi values
              ('ha_noi', 'Thành phố Hà Nội', 'Bac', :t, 152, 60, 70, 'Xấu', '#ff0000',
               'Hạn chế ra ngoài.', :t),
              ('ho_chi_minh', 'Thành phố Hồ Chí Minh', 'Nam', :t, 45, 8, 10, 'Tốt', '#00e400',
               'Không khí tốt.', :t)"""), {"t": NOW})
        for h in range(48):
            conn.execute(text("""insert into marts.fct_air_quality_hourly
                (location_id, observed_at, us_aqi, pm2_5) values
                ('ha_noi', :t, :a, 30), ('ho_chi_minh', :t, 50, 10)"""),
                {"t": NOW - timedelta(hours=h), "a": 100 + h})
            conn.execute(text("""insert into marts.mart_aqi_forecast values
                ('ha_noi', :t, 90, 20, 'Trung bình')"""), {"t": NOW + timedelta(hours=h + 1)})
        for d in range(1, 10):
            conn.execute(text("""insert into marts.mart_daily_aqi values
                ('ha_noi', 'Thành phố Hà Nội', 'Bac', :d, 120, 160, 5),
                ('ho_chi_minh', 'Thành phố Hồ Chí Minh', 'Nam', :d, 50, 60, 0)"""),
                {"d": today_vn - timedelta(days=d)})
    yield test_engine
    with test_engine.begin() as conn:
        conn.execute(text("drop schema if exists marts cascade"))
