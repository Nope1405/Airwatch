"""Chạy pipeline theo giờ: extract -> silver (-> load -> dbt build -> cảnh báo ở các GĐ sau).

Chạy tay:              python -m pipelines.run
Task Scheduler gọi:    scripts/run_hourly.ps1 (ghi log vào logs/)
GĐ 4: Airflow DAG gọi lại đúng các hàm bước bên dưới, nên giữ mỗi bước là một hàm thuần.
"""

from __future__ import annotations

import logging
import sys
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from pipelines.extract import extract_hourly, load_locations
from pipelines.transform import bronze_files_to_silver

log = logging.getLogger("airwatch.run")


def step_extract(fetched_at: datetime, client: httpx.Client | None = None) -> list[str]:
    return extract_hourly(load_locations(), fetched_at, client=client)


def step_silver(bronze_paths: list[str]) -> dict[str, int]:
    return bronze_files_to_silver(bronze_paths)


# TODO (GĐ 2): step_load (upsert silver -> staging), step_dbt (dbt build)
# TODO (GĐ 3): step_alerts (kiểm tra freshness -> gửi cảnh báo)


def run_hourly(client: httpx.Client | None = None) -> dict[str, Any]:
    """Một lần chạy. Trả thống kê để log (và sau này ghi vào bảng pipeline_runs)."""
    fetched_at = datetime.now(UTC).replace(microsecond=0)
    stats: dict[str, Any] = {"fetched_at": fetched_at.isoformat()}
    log.info("Bắt đầu run fetched_at=%s", stats["fetched_at"])

    started = time.perf_counter()
    paths = step_extract(fetched_at, client)
    stats["bronze_files"] = len(paths)
    stats["extract_seconds"] = round(time.perf_counter() - started, 1)

    started = time.perf_counter()
    stats["silver_rows"] = step_silver(paths)
    stats["silver_seconds"] = round(time.perf_counter() - started, 1)

    log.info("Xong run: %s", stats)
    return stats


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # URL quá dài, extract đã log gọn
    try:
        run_hourly()
    except Exception:
        log.exception("Pipeline lỗi, dừng.")
        sys.exit(1)


if __name__ == "__main__":
    main()
