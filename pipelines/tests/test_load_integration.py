"""Test nạp vào PostgreSQL thật (database airwatch_test). Bỏ qua nếu chưa cấu hình .env.

Chạy riêng: pytest -m integration
"""

from datetime import UTC, date, datetime

import polars as pl
import pytest
from sqlalchemy import text

from pipelines import load, transform
from pipelines.config import get_settings
from pipelines.testing import db_unavailable

pytestmark = pytest.mark.integration


@pytest.fixture
def engine():
    settings = get_settings()
    if not settings.postgres_password:
        db_unavailable("chưa có POSTGRES_PASSWORD trong .env")
    eng = load.get_engine(settings.test_db_url)
    try:
        with eng.connect():
            pass
    except Exception as exc:  # noqa: BLE001
        db_unavailable(f"không kết nối được airwatch_test: {exc}")
    with eng.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {load.RAW_SCHEMA} CASCADE"))
    yield eng
    with eng.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {load.RAW_SCHEMA} CASCADE"))
    eng.dispose()


def _rows(pm25: float, fetched_hour: int) -> pl.DataFrame:
    fetched = datetime(2026, 12, 16, fetched_hour, tzinfo=UTC)
    df = pl.DataFrame({
        "location_id": ["ha_noi", "ha_noi", "ho_chi_minh"],
        "observed_at": [datetime(2026, 12, 16, h, tzinfo=UTC) for h in (0, 1, 0)],
        "pm2_5": [pm25, None, 12.0],
        "fetched_at": [fetched] * 3,
        "source": ["air_quality"] * 3,
    })
    missing = [c for c in transform.VALUE_COLUMNS["air_quality"] if c not in df.columns]
    df = df.with_columns([pl.lit(None, pl.Float64).alias(c) for c in missing])
    return transform.conform(df, "air_quality")


def test_upsert_is_idempotent_and_updates(engine):
    load.ensure_raw_tables(engine)
    load.ensure_raw_tables(engine)  # gọi lại không lỗi

    assert load.upsert(engine, "air_quality", _rows(30.0, 2)) == 3
    load.upsert(engine, "air_quality", _rows(45.5, 3))  # cùng khoá, giá trị mới
    load.reconcile(engine, "air_quality", _rows(45.5, 3))

    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT location_id, pm2_5, us_aqi FROM raw.air_quality_hourly "
            "WHERE observed_at = '2026-12-16 00:00+00' ORDER BY location_id"
        )).all()
    assert rows == [("ha_noi", 45.5, None), ("ho_chi_minh", 12.0, None)]


def test_reconcile_detects_missing_rows(engine):
    load.ensure_raw_tables(engine)
    load.upsert(engine, "air_quality", _rows(30.0, 2).head(1))
    with pytest.raises(load.ReconciliationError, match=str(date(2026, 12, 16))):
        load.reconcile(engine, "air_quality", _rows(30.0, 2))
