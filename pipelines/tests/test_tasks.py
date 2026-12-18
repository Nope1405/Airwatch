"""Các bước chạy riêng cho Airflow (pipelines/tasks.py), trên lake local và lake S3."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from pipelines import storage, tasks

RUN_TS = datetime(2026, 12, 18, 5, 0, tzinfo=UTC)


@pytest.fixture(params=["local", "s3"])
def any_lake(request):
    """Chạy cùng một test trên lake local và lake S3 (moto thay MinIO)."""
    return request.getfixturevalue("lake" if request.param == "local" else "s3_lake")


def test_parse_run_ts_normalizes_to_utc():
    assert tasks.parse_run_ts("2026-12-18 12:00:00.123456+07:00") == RUN_TS
    with pytest.raises(ValueError):
        tasks.parse_run_ts("2026-12-18T05:00:00")


def test_steps_pass_results_through_manifest(any_lake, sleeps, mock_client, monkeypatch):
    manifest = tasks.task_extract(RUN_TS, client=mock_client)
    assert len(manifest["bronze"]) == 2 * 34
    assert storage.read_json(tasks.manifest_path(RUN_TS))["bronze"] == manifest["bronze"]

    manifest = tasks.task_silver(RUN_TS)
    assert set(manifest["silver"]) == {"air_quality", "weather"}
    assert manifest["silver"]["air_quality"]["rows"] > 0

    loaded_with = {}

    def fake_load(silver):
        loaded_with.update(silver)
        return {dataset: w.rows for dataset, w in silver.items()}

    monkeypatch.setattr(tasks, "step_load", fake_load)
    manifest = tasks.task_load(RUN_TS)
    assert manifest["loaded"] == {k: v["rows"] for k, v in manifest["silver"].items()}
    days = loaded_with["air_quality"].days
    assert days and all(isinstance(d, date) for d in days)


def test_silver_retry_gives_same_result(any_lake, sleeps, mock_client):
    tasks.task_extract(RUN_TS, client=mock_client)
    first = tasks.task_silver(RUN_TS)["silver"]
    assert tasks.task_silver(RUN_TS)["silver"] == first


def test_step_without_extract_fails_clearly(any_lake):
    with pytest.raises(RuntimeError, match="extract"):
        tasks.task_silver(RUN_TS)


def test_cli_requires_run_ts(capsys):
    with pytest.raises(SystemExit):
        tasks.main(["silver"])
    assert "--run-ts" in capsys.readouterr().err
