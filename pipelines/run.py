"""Chạy pipeline theo giờ: extract -> silver -> load (raw) -> dbt build -> cảnh báo.

Chạy tay:              python -m pipelines.run
Chỉ lake (không DWH):  python -m pipelines.run --skip-warehouse
Task Scheduler gọi:    scripts/run_hourly.ps1 (ghi log vào logs/)
GĐ 4: Airflow DAG gọi lại đúng các hàm bước bên dưới, nên giữ mỗi bước là một hàm thuần.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from pipelines.dbt_runner import run_dbt
from pipelines.extract import extract_hourly, load_locations
from pipelines.load import get_engine, load_days
from pipelines.transform import SilverWrite, bronze_files_to_silver

log = logging.getLogger("airwatch.run")


def step_extract(fetched_at: datetime, client: httpx.Client | None = None) -> list[str]:
    return extract_hourly(load_locations(), fetched_at, client=client)


def step_silver(bronze_paths: list[str]) -> dict[str, SilverWrite]:
    return bronze_files_to_silver(bronze_paths)


def step_load(silver: dict[str, SilverWrite]) -> dict[str, int]:
    """Nạp lại các partition silver vừa ghi vào raw (upsert + đối soát)."""
    engine = get_engine()
    try:
        return {dataset: load_days(dataset, w.days, engine) for dataset, w in silver.items()}
    finally:
        engine.dispose()


def step_dbt() -> None:
    """dbt build (seed + model + test), rồi kiểm tra freshness của nguồn."""
    run_dbt(["build"])
    run_dbt(["source", "freshness"])


def step_alerts() -> dict[str, Any]:
    """Gửi cảnh báo Telegram (chưa có token thì chỉ chạy thử). Lỗi ở đây không làm hỏng run."""
    from app.alerts.job import step_alerts as run_alerts  # import muộn: app là phần SE

    try:
        return run_alerts()
    except Exception:  # noqa: BLE001 - dữ liệu đã cập nhật xong, chỉ ghi lỗi
        log.exception("Job cảnh báo lỗi")
        return {"error": True}


def run_hourly(client: httpx.Client | None = None, with_warehouse: bool = True) -> dict[str, Any]:
    """Một lần chạy. Trả thống kê để log (và sau này ghi vào bảng pipeline_runs)."""
    fetched_at = datetime.now(UTC).replace(microsecond=0)
    stats: dict[str, Any] = {"fetched_at": fetched_at.isoformat()}
    log.info("Bắt đầu run fetched_at=%s", stats["fetched_at"])

    def timed(name: str, fn, *args):
        started = time.perf_counter()
        result = fn(*args)
        stats[f"{name}_seconds"] = round(time.perf_counter() - started, 1)
        return result

    paths = timed("extract", step_extract, fetched_at, client)
    stats["bronze_files"] = len(paths)

    silver = timed("silver", step_silver, paths)
    stats["silver_rows"] = {dataset: w.rows for dataset, w in silver.items()}

    if with_warehouse:
        stats["loaded_rows"] = timed("load", step_load, silver)
        timed("dbt", step_dbt)
        stats["alerts"] = timed("alerts", step_alerts)

    log.info("Xong run: %s", stats)
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy pipeline một lần")
    parser.add_argument("--skip-warehouse", action="store_true",
                        help="chỉ extract + silver, không nạp DWH và không chạy dbt")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # URL quá dài, extract đã log gọn
    try:
        run_hourly(with_warehouse=not args.skip_warehouse)
    except Exception:
        log.exception("Pipeline lỗi, dừng.")
        sys.exit(1)


if __name__ == "__main__":
    main()
