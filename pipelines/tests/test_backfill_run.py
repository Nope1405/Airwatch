from datetime import UTC, date, datetime, timedelta

import polars as pl
import pytest

from pipelines import backfill, run, storage


def test_date_chunks_cover_range_without_overlap():
    chunks = backfill.date_chunks(date(2025, 1, 1), date(2025, 3, 5), 31)
    assert chunks[0] == (date(2025, 1, 1), date(2025, 1, 31))
    assert chunks[-1][1] == date(2025, 3, 5)
    for (_, end), (start, _) in zip(chunks, chunks[1:], strict=False):
        assert start == end + timedelta(days=1)
    assert backfill.date_chunks(date(2025, 1, 1), date(2025, 1, 1), 31) == [
        (date(2025, 1, 1), date(2025, 1, 1))
    ]
    with pytest.raises(ValueError):
        backfill.date_chunks(date(2025, 1, 2), date(2025, 1, 1), 31)


def test_dry_run_estimates_without_calling_api(lake, sleeps, mock_client, sent_requests):
    summary = backfill.backfill("air_quality", date(2022, 1, 1), date(2022, 9, 3), 31,
                                dry_run=True, client=mock_client)
    assert summary["start"] == date(2022, 8, 4), "không khí chỉ có từ 2022-08-04"
    assert summary["chunks"] == 1
    assert summary["estimated_calls"] == round(34 * 31 / 14)
    assert sent_requests == []


def test_backfill_weather_uses_archive_era5_and_pauses(lake, sleeps, mock_client, sent_requests):
    summary = backfill.backfill("weather", date(2025, 1, 1), date(2025, 1, 3), 2,
                                client=mock_client)
    assert len(sent_requests) == 2  # 2 khối
    q = sent_requests[0].url.params
    assert sent_requests[0].url.host == "archive-api.open-meteo.com"
    assert (q["models"], q["start_date"], q["end_date"]) == ("era5", "2025-01-01", "2025-01-02")
    assert sleeps, "phải nghỉ giữa các khối"
    assert summary["rows"] == 34 * 24 * 3

    jan2 = storage.read_parquet(storage.silver_partition_path("weather", date(2025, 1, 2)))
    assert jan2.height == 34 * 24
    assert set(jan2["source"]) == {"weather_archive"}


def test_run_hourly_writes_bronze_and_silver(lake, sleeps, mock_client):
    stats = run.run_hourly(client=mock_client, with_warehouse=False)
    assert stats["bronze_files"] == 2 * 34
    assert set(stats["silver_rows"]) == {"air_quality", "weather"}

    today = datetime.now(UTC).date()
    aq = storage.read_parquet(storage.silver_partition_path("air_quality", today))
    assert aq.height == 34 * 24
    assert aq.select(pl.struct("location_id", "observed_at").is_unique().all()).item()

    # Chạy lại: số dòng không đổi (idempotent)
    run.run_hourly(client=mock_client, with_warehouse=False)
    again = storage.read_parquet(storage.silver_partition_path("air_quality", today))
    assert again.height == 34 * 24


def test_run_hourly_loads_then_dbt_then_alerts(lake, sleeps, mock_client, monkeypatch):
    calls = []
    monkeypatch.setattr(run, "step_load", lambda silver: calls.append(("load", silver)) or {})
    monkeypatch.setattr(run, "step_dbt", lambda: calls.append(("dbt", None)))
    monkeypatch.setattr(run, "step_alerts", lambda: calls.append(("alerts", None)) or {})
    run.run_hourly(client=mock_client)
    assert [name for name, _ in calls] == ["load", "dbt", "alerts"]
    silver = calls[0][1]
    assert set(silver) == {"air_quality", "weather"}
    assert datetime.now(UTC).date() in silver["air_quality"].days
