"""Nạp dữ liệu quá khứ theo khoảng ngày.

Ví dụ:
    python -m pipelines.backfill --dataset weather --start 2025-01-01 --end 2025-12-31
"""

from __future__ import annotations

import argparse
import logging
from datetime import date

log = logging.getLogger("airwatch.backfill")


def backfill(dataset: str, start: date, end: date, chunk_days: int = 31) -> None:
    """Chia [start, end] thành các khúc `chunk_days` ngày, mỗi khúc gọi API một lần / tỉnh.

    TODO (GĐ 1): extract (historical) -> bronze_to_silver cho từng ngày -> (GĐ 2) load.
    Air quality lấy được xa tới đâu thì ghi vào docs/data_exploration.md.
    """
    raise NotImplementedError


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=["air_quality", "weather"], required=True)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--chunk-days", type=int, default=31)
    args = parser.parse_args()
    if args.start > args.end:
        parser.error("--start phải trước hoặc bằng --end")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    backfill(args.dataset, args.start, args.end, args.chunk_days)


if __name__ == "__main__":
    main()
