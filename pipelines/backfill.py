"""Nạp dữ liệu quá khứ theo khoảng ngày (decisions.md D14).

Ví dụ:
    python -m pipelines.backfill --dataset weather --start 2025-01-01 --end 2025-12-31 --dry-run
    python -m pipelines.backfill --dataset air_quality --start 2022-08-04 --end 2024-06-30

Mỗi khối (mặc định 31 ngày) là một request cho cả 34 tỉnh. Giữa các khối, chương trình tự
nghỉ để không vượt giới hạn lượt gọi theo giờ của Open-Meteo.
"""

from __future__ import annotations

import argparse
import logging
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx

from pipelines.dbt_runner import run_dbt
from pipelines.extract import (
    AIR_QUALITY,
    WEATHER_ARCHIVE,
    estimate_api_calls,
    extract,
    get_endpoint,
    load_locations,
)
from pipelines.load import load_days
from pipelines.transform import bronze_files_to_silver

log = logging.getLogger("airwatch.backfill")

AIR_QUALITY_FIRST_DAY = date(2022, 8, 4)  # data_exploration.md: trước ngày này toàn null
HOURLY_CALL_BUDGET = 4500  # giới hạn 5.000 lượt/giờ, chừa phần cho lịch chạy hằng giờ
DAILY_CALL_LIMIT = 10_000

DATASET_ENDPOINTS = {"air_quality": AIR_QUALITY, "weather": WEATHER_ARCHIVE}

_sleep: Callable[[float], None] = time.sleep


def date_chunks(start: date, end: date, chunk_days: int) -> list[tuple[date, date]]:
    """Chia [start, end] thành các khối liên tiếp, không chồng nhau, mỗi khối tối đa chunk_days."""
    if start > end:
        raise ValueError("start phải trước hoặc bằng end")
    chunks = []
    cur = start
    while cur <= end:
        chunk_end = min(cur + timedelta(days=chunk_days - 1), end)
        chunks.append((cur, chunk_end))
        cur = chunk_end + timedelta(days=1)
    return chunks


def backfill(
    dataset: str,
    start: date,
    end: date,
    chunk_days: int = 31,
    *,
    dry_run: bool = False,
    pause_seconds: float | None = None,
    client: httpx.Client | None = None,
    with_warehouse: bool = False,
) -> dict[str, Any]:
    """with_warehouse=True: nạp từng khối vào raw ngay sau silver, cuối cùng chạy dbt build."""
    endpoint_name = DATASET_ENDPOINTS[dataset]
    if dataset == "air_quality" and start < AIR_QUALITY_FIRST_DAY:
        log.warning("Không khí chỉ có từ %s, đổi start %s -> %s", AIR_QUALITY_FIRST_DAY, start,
                    AIR_QUALITY_FIRST_DAY)
        start = AIR_QUALITY_FIRST_DAY

    locations = load_locations()
    n_vars = len(get_endpoint(endpoint_name).variables)
    chunks = date_chunks(start, end, chunk_days)
    calls = [estimate_api_calls(len(locations), (e - s).days + 1, n_vars) for s, e in chunks]
    total_calls = sum(calls)
    summary: dict[str, Any] = {
        "dataset": dataset,
        "start": start,
        "end": end,
        "chunks": len(chunks),
        "estimated_calls": round(total_calls),
        "rows": 0,
    }
    log.info("%s %s -> %s: %d khối, ước tính %.0f lượt gọi", dataset, start, end, len(chunks),
             total_calls)
    if total_calls > DAILY_CALL_LIMIT * 0.8:
        log.warning("Ước tính vượt 80%% giới hạn %d lượt/ngày: nên chia nhỏ khoảng ngày",
                    DAILY_CALL_LIMIT)
    if dry_run:
        return summary

    for i, ((chunk_start, chunk_end), chunk_calls) in enumerate(zip(chunks, calls, strict=True)):
        fetched_at = datetime.now(UTC).replace(microsecond=0)
        paths = extract(
            endpoint_name,
            locations,
            fetched_at,
            start=chunk_start,
            end=chunk_end,
            client=client,
            tag=f"{chunk_start:%Y%m%d}-{chunk_end:%Y%m%d}",
        )
        written = bronze_files_to_silver(paths)
        summary["rows"] += sum(w.rows for w in written.values())
        if with_warehouse:
            for ds, w in written.items():
                load_days(ds, w.days)
        log.info("Khối %d/%d %s -> %s xong", i + 1, len(chunks), chunk_start, chunk_end)

        if i < len(chunks) - 1:
            wait = pause_seconds if pause_seconds is not None else (
                chunk_calls * 3600 / HOURLY_CALL_BUDGET
            )
            if wait > 0:
                log.info("Nghỉ %.0fs để không vượt giới hạn lượt gọi theo giờ", wait)
                _sleep(wait)

    if with_warehouse:
        run_dbt(["build"])
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", choices=sorted(DATASET_ENDPOINTS), required=True)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--chunk-days", type=int, default=31)
    parser.add_argument("--pause", type=float, default=None,
                        help="số giây nghỉ giữa các khối (mặc định tự tính theo quota)")
    parser.add_argument("--dry-run", action="store_true", help="chỉ in ước tính, không gọi API")
    parser.add_argument("--skip-warehouse", action="store_true",
                        help="chỉ ghi lake, không nạp DWH và không chạy dbt")
    args = parser.parse_args()
    if args.start > args.end:
        parser.error("--start phải trước hoặc bằng --end")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # URL quá dài, extract đã log gọn
    summary = backfill(args.dataset, args.start, args.end, args.chunk_days,
                       dry_run=args.dry_run, pause_seconds=args.pause,
                       with_warehouse=not args.skip_warehouse)
    log.info("Tổng kết: %s", summary)


if __name__ == "__main__":
    main()
