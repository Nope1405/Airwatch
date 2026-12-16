from datetime import UTC, date, datetime, timedelta

import httpx
import polars as pl
import pytest

from pipelines import extract, storage, transform
from pipelines.extract import AIR_QUALITY_VARS, WEATHER_VARS

from .conftest import load_fixture

T0 = datetime(2026, 12, 16, 7, tzinfo=UTC)


def _aq_frame(index=0, fetched_at=T0):
    payload = load_fixture("air_quality_2_locations.json")[index]
    return transform.hourly_payload_to_frame(payload, "ha_noi", fetched_at, "air_quality",
                                             AIR_QUALITY_VARS)


def test_payload_to_frame_types_and_utc():
    df = _aq_frame()
    assert df.height == 4
    assert df.schema["observed_at"] == pl.Datetime("us", "UTC")
    assert df.schema["us_aqi"] == pl.Float64  # API trả số nguyên
    assert df["observed_at"][0] == datetime(2026, 12, 16, 22, tzinfo=UTC)
    assert df["fetched_at"].unique().to_list() == [T0]
    assert set(df["source"]) == {"air_quality"}


def test_payload_not_in_utc_is_rejected():
    payload = load_fixture("air_quality_2_locations.json")[0] | {"utc_offset_seconds": 25200}
    with pytest.raises(ValueError, match="UTC"):
        transform.hourly_payload_to_frame(payload, "ha_noi", T0, "air_quality", AIR_QUALITY_VARS)


def test_clean_nulls_invalid_values_and_drops_empty_rows():
    df = transform.clean(_aq_frame(), AIR_QUALITY_VARS)
    assert df.height == 3, "giờ cuối toàn null phải bị bỏ"
    assert df["ozone"][1] is None, "ozone âm -> null"
    assert df["pm2_5"][1] == 28.4, "các cột khác của dòng đó giữ nguyên"


def test_clean_weather_ranges():
    df = pl.DataFrame({
        "temperature_2m": [25.0, 80.0],
        "relative_humidity_2m": [101.0, 50.0],
        "precipitation": [-0.1, 0.0],
        "wind_speed_10m": [5.0, 5.0],
        "wind_direction_10m": [361.0, 0.0],
    })
    out = transform.clean(df, WEATHER_VARS)
    assert out["temperature_2m"].to_list() == [25.0, None]
    assert out["relative_humidity_2m"].to_list() == [None, 50.0]
    assert out["precipitation"].to_list() == [None, 0.0]
    assert out["wind_direction_10m"].to_list() == [None, 0.0]


def _rows(source, fetched_at, pm2_5, us_aqi):
    return pl.DataFrame({
        "location_id": ["ha_noi"],
        "observed_at": [datetime(2026, 12, 17, 0, tzinfo=UTC)],
        "pm2_5": [pm2_5],
        "us_aqi": [us_aqi],
        "fetched_at": [fetched_at],
        "source": [source],
    }, schema_overrides={"pm2_5": pl.Float64, "us_aqi": pl.Float64})


def test_keep_latest_takes_newest_non_null_per_column():
    df = pl.concat([
        _rows("air_quality", T0, 30.0, 70.0),
        _rows("air_quality", T0 + timedelta(hours=1), None, 72.0),  # bản mới: pm2_5 null
    ])
    out = transform.keep_latest(df, ["pm2_5", "us_aqi"])
    assert out.height == 1
    assert out["pm2_5"][0] == 30.0, "null không được ghi đè giá trị đã có"
    assert out["us_aqi"][0] == 72.0, "giá trị khác null mới nhất thắng"
    assert out["fetched_at"][0] == T0 + timedelta(hours=1)


def test_keep_latest_prefers_archive_over_newer_forecast():
    df = pl.concat([
        _rows("weather_archive", T0, 20.0, 1.0),
        _rows("weather_forecast", T0 + timedelta(days=1), 25.0, 2.0),
    ])
    out = transform.keep_latest(df, ["pm2_5", "us_aqi"])
    assert out["pm2_5"][0] == 20.0
    assert out["source"][0] == "weather_archive"


def _write_bronze(locations, fetched_at):
    by_id = {loc.location_id: loc for loc in locations}
    handler = lambda request: httpx.Response(  # noqa: E731
        200, json=load_fixture("air_quality_2_locations.json")
    )
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return extract.extract(extract.AIR_QUALITY, [by_id["ha_noi"], by_id["ho_chi_minh"]],
                           fetched_at, client=client)


def test_bronze_to_silver_partitions_by_day_and_is_idempotent(lake, sleeps, locations):
    paths = _write_bronze(locations, T0)
    first = transform.bronze_files_to_silver(paths)
    # HN: 3 giờ (giờ cuối toàn null bị bỏ); HCM: 3 giờ (00:00 chỉ còn us_aqi)
    days = [date(2026, 12, 16), date(2026, 12, 17)]
    assert first == {"air_quality": transform.SilverWrite(6, days)}
    assert transform.read_silver("air_quality", [*days, date(2026, 12, 18)]).height == 6

    day1 = storage.read_parquet(storage.silver_partition_path("air_quality", date(2026, 12, 16)))
    day2 = storage.read_parquet(storage.silver_partition_path("air_quality", date(2026, 12, 17)))
    assert day1.height == 4 and day2.height == 2
    assert list(day1.schema) == list(transform.silver_schema("air_quality"))

    # Chạy lại cùng file bronze: không sinh dòng trùng, dữ liệu y hệt
    transform.bronze_files_to_silver(paths)
    again = storage.read_parquet(storage.silver_partition_path("air_quality", date(2026, 12, 16)))
    assert again.equals(day1)

    # Lần lấy sau (fetched_at mới hơn, cùng dữ liệu) vẫn không sinh dòng trùng
    transform.bronze_files_to_silver(_write_bronze(locations, T0 + timedelta(hours=1)))
    later = storage.read_parquet(storage.silver_partition_path("air_quality", date(2026, 12, 16)))
    assert later.height == 4
    assert later.select(pl.struct(transform.KEY_COLUMNS).is_unique().all()).item()


def test_completeness_report(lake, sleeps, locations):
    transform.bronze_files_to_silver(_write_bronze(locations, T0))
    report = transform.completeness("air_quality", date(2026, 12, 16))
    assert dict(report.iter_rows()) == {"ha_noi": 2, "ho_chi_minh": 2}
    assert transform.completeness("weather", date(2026, 12, 16)).height == 0
