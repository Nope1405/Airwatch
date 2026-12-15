"""Chạy pipeline theo giờ: extract -> silver -> load -> dbt build -> cảnh báo.

Windows Task Scheduler gọi:  .venv\\Scripts\\python.exe -m pipelines.run
GĐ 4: Airflow DAG gọi lại đúng các hàm bước bên dưới, nên giữ mỗi bước là một hàm thuần.
"""

from __future__ import annotations

import logging
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime

log = logging.getLogger("airwatch.run")


def step_extract(fetched_at: datetime) -> int:
    """TODO (GĐ 1): load_locations -> extract_air_quality + extract_weather. Trả số file."""
    raise NotImplementedError


def step_silver(fetched_at: datetime) -> int:
    """TODO (GĐ 1): bronze_to_silver cho các ngày bị ảnh hưởng.

    Gồm hôm qua, hôm nay và các ngày dự báo.
    """
    raise NotImplementedError


def step_load(fetched_at: datetime) -> int:
    """TODO (GĐ 2): upsert silver -> staging."""
    raise NotImplementedError


def step_dbt(fetched_at: datetime) -> int:
    """TODO (GĐ 2): subprocess chạy `dbt build` (venv .venv-dbt), lỗi thì raise."""
    raise NotImplementedError


def step_alerts(fetched_at: datetime) -> int:
    """TODO (GĐ 3): kiểm tra freshness -> gửi cảnh báo. Trả số cảnh báo đã gửi."""
    raise NotImplementedError


# Bật dần từng bước khi làm xong giai đoạn tương ứng.
STEPS: list[tuple[str, Callable[[datetime], int]]] = [
    ("extract", step_extract),
    ("silver", step_silver),
    # ("load", step_load),
    # ("dbt", step_dbt),
    # ("alerts", step_alerts),
]


def run_hourly() -> None:
    fetched_at = datetime.now(UTC).replace(microsecond=0)
    log.info("Bắt đầu run fetched_at=%s", fetched_at.isoformat())
    for name, fn in STEPS:
        started = time.perf_counter()
        count = fn(fetched_at)
        log.info("step=%s rows=%s seconds=%.1f", name, count, time.perf_counter() - started)
    log.info("Xong run fetched_at=%s", fetched_at.isoformat())


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        run_hourly()
    except Exception:
        log.exception("Pipeline lỗi, dừng.")
        sys.exit(1)


if __name__ == "__main__":
    main()
