from datetime import UTC, date, datetime, timedelta, timezone

import polars as pl
import pytest

from pipelines import storage
from pipelines.config import get_settings


def test_bronze_path_uses_utc_fetch_date(lake):
    vn = timezone(timedelta(hours=7))
    fetched_at = datetime(2026, 12, 16, 6, 30, tzinfo=vn)  # = 2026-12-15 23:30 UTC
    path = storage.bronze_path("air_quality", "ha_noi", fetched_at)
    assert path.endswith("bronze/air_quality/fetch_date=2026-12-15/ha_noi_20261215T233000Z.json")


def test_bronze_path_with_tag(lake):
    path = storage.bronze_path("weather_archive", "hue", datetime(2026, 12, 16, tzinfo=UTC),
                               tag="20250101-20250131")
    assert path.endswith("hue_20261216T000000Z_20250101-20250131.json")


def test_bronze_path_rejects_naive_datetime(lake):
    with pytest.raises(ValueError):
        storage.bronze_path("air_quality", "ha_noi", datetime(2026, 12, 15, 9))


def test_silver_partition_path(lake):
    path = storage.silver_partition_path("air_quality", date(2026, 12, 15))
    assert path.endswith("silver/air_quality/date=2026-12-15/part-0.parquet")


def test_json_roundtrip(lake):
    path = storage.bronze_path("weather_forecast", "hue", datetime(2026, 12, 15, tzinfo=UTC))
    storage.write_json(path, {"hourly": {"time": ["2026-12-15T00:00"]}})
    assert storage.read_json(path)["hourly"]["time"] == ["2026-12-15T00:00"]
    assert storage.list_files(storage.join(storage.lake_root(), "bronze"), "*.json") == [path]


def test_parquet_roundtrip_leaves_no_temp_file(lake):
    path = storage.silver_partition_path("weather", date(2026, 12, 15))
    assert storage.read_parquet(path) is None
    storage.write_parquet(pl.DataFrame({"a": [1, 2]}), path)
    storage.write_parquet(pl.DataFrame({"a": [3]}), path)  # ghi đè
    assert storage.read_parquet(path)["a"].to_list() == [3]
    assert storage.list_files(storage.join(storage.lake_root(), "silver"), "*.tmp") == []


def test_remote_lake_not_supported_yet(monkeypatch):
    monkeypatch.setenv("LAKE_PATH", "s3://lake")
    get_settings.cache_clear()
    try:
        assert storage.lake_root() == "s3://lake"
        with pytest.raises(NotImplementedError):
            storage.read_json("s3://lake/x.json")
    finally:
        get_settings.cache_clear()
