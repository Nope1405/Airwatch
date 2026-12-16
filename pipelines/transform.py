"""Transform: bronze (JSON) -> silver (Parquet, bảng dài).

Mỗi (location_id, observed_at) một dòng; silver chia partition theo ngày quan trắc (UTC).
Gộp tăng dần và giữ giá trị khác null mới nhất: docs/decisions.md D12, D13.

Xem độ đầy đủ của silver cho một ngày:
    python -m pipelines.transform --report 2026-12-16
"""

from __future__ import annotations

import argparse
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import polars as pl

from pipelines import storage
from pipelines.extract import (
    AIR_QUALITY,
    AIR_QUALITY_VARS,
    WEATHER_ARCHIVE,
    WEATHER_FORECAST,
    WEATHER_VARS,
)

log = logging.getLogger("airwatch.transform")

KEY_COLUMNS = ["location_id", "observed_at"]
UTC_DATETIME = pl.Datetime("us", "UTC")

# endpoint bronze -> (dataset silver, độ ưu tiên khi trùng khoá)
ENDPOINTS: dict[str, tuple[str, int]] = {
    AIR_QUALITY: ("air_quality", 1),
    WEATHER_FORECAST: ("weather", 1),
    WEATHER_ARCHIVE: ("weather", 2),  # ERA5 thay dữ liệu dự báo khi đã có
}
VALUE_COLUMNS: dict[str, list[str]] = {
    "air_quality": AIR_QUALITY_VARS,
    "weather": WEATHER_VARS,
}

# Khoảng hợp lệ (min, max); None = không giới hạn. Mặc định: không âm.
VALID_RANGES: dict[str, tuple[float | None, float | None]] = {
    "temperature_2m": (-60, 60),
    "relative_humidity_2m": (0, 100),
    "wind_direction_10m": (0, 360),
}


def silver_schema(dataset: str) -> dict[str, pl.DataType]:
    """Hợp đồng dữ liệu của silver. Thay đổi schema -> ghi vào docs/decisions.md."""
    return {
        "location_id": pl.String(),
        "observed_at": UTC_DATETIME,
        **{c: pl.Float64() for c in VALUE_COLUMNS[dataset]},
        "fetched_at": UTC_DATETIME,
        "source": pl.String(),
    }


def conform(df: pl.DataFrame, dataset: str) -> pl.DataFrame:
    """Đúng thứ tự cột và kiểu dữ liệu của silver."""
    return df.select([pl.col(c).cast(t) for c, t in silver_schema(dataset).items()])


def hourly_payload_to_frame(
    response: dict[str, Any],
    location_id: str,
    fetched_at: datetime,
    source: str,
    value_columns: list[str],
) -> pl.DataFrame:
    """'Duỗi' response["hourly"] (các mảng song song) thành bảng dài."""
    if response.get("utc_offset_seconds", 0) != 0:
        raise ValueError("Phản hồi không ở UTC (cần timezone=GMT, decisions.md D1)")

    hourly = response["hourly"]
    n = len(hourly["time"])
    columns = {
        "observed_at": pl.Series(hourly["time"], dtype=pl.String).str.to_datetime(
            "%Y-%m-%dT%H:%M", time_zone="UTC", time_unit="us"
        ),
        # us_aqi, độ ẩm, hướng gió API trả số nguyên -> ép về Float64 cho thống nhất
        **{
            c: pl.Series(c, hourly.get(c, [None] * n), dtype=pl.Float64, strict=False)
            for c in value_columns
        },
    }
    return pl.DataFrame(columns).with_columns(
        pl.lit(location_id).alias("location_id"),
        pl.lit(fetched_at).cast(UTC_DATETIME).alias("fetched_at"),
        pl.lit(source).alias("source"),
    )


def clean(df: pl.DataFrame, value_columns: list[str]) -> pl.DataFrame:
    """Giá trị ngoài khoảng hợp lệ -> null; bỏ dòng mà mọi chỉ số đều null (D13)."""
    exprs = []
    for c in value_columns:
        lo, hi = VALID_RANGES.get(c, (0, None))
        ok = pl.lit(True)
        if lo is not None:
            ok = ok & (pl.col(c) >= lo)
        if hi is not None:
            ok = ok & (pl.col(c) <= hi)
        exprs.append(pl.when(ok).then(pl.col(c)).otherwise(None).alias(c))
    return df.with_columns(exprs).filter(pl.any_horizontal(pl.col(value_columns).is_not_null()))


def keep_latest(df: pl.DataFrame, value_columns: list[str]) -> pl.DataFrame:
    """Mỗi (location_id, observed_at) một dòng (D12).

    Với từng cột: lấy giá trị KHÁC NULL của dòng có ưu tiên nguồn cao nhất, rồi fetched_at mới nhất.
    Nhờ vậy giờ cuối chuỗi dự báo (null) không ghi đè giá trị đã có.
    """
    priority = {source: p for source, (_, p) in ENDPOINTS.items()}
    return (
        df.with_columns(
            pl.col("source").replace_strict(priority, default=0, return_dtype=pl.Int8).alias("_p")
        )
        .sort([*KEY_COLUMNS, "_p", "fetched_at"])
        .group_by(KEY_COLUMNS, maintain_order=True)
        .agg(
            *[pl.col(c).drop_nulls().last() for c in value_columns],
            pl.col("fetched_at").max(),
            pl.col("source").last(),
        )
        .sort(KEY_COLUMNS)
    )


@dataclass
class SilverWrite:
    """Kết quả ghi silver của một dataset: tổng số dòng và các partition ngày đã ghi."""

    rows: int = 0
    days: list[date] = field(default_factory=list)


def merge_into_silver(dataset: str, new_rows: pl.DataFrame) -> SilverWrite:
    """Gộp dữ liệu mới vào từng partition ngày của silver.

    Đọc partition cũ + dữ liệu mới -> keep_latest -> ghi đè cả partition.
    Chạy lại với cùng dữ liệu cho ra đúng partition cũ (idempotent).
    """
    value_columns = VALUE_COLUMNS[dataset]
    result = SilverWrite()
    with_day = new_rows.with_columns(pl.col("observed_at").dt.date().alias("_day"))
    for key, part in with_day.partition_by("_day", as_dict=True).items():
        day: date = key[0] if isinstance(key, tuple) else key
        path = storage.silver_partition_path(dataset, day)
        frames = [conform(part, dataset)]
        existing = storage.read_parquet(path)
        if existing is not None:
            frames.insert(0, conform(existing, dataset))
        merged = conform(keep_latest(pl.concat(frames), value_columns), dataset)
        storage.write_parquet(merged, path)
        result.rows += merged.height
        result.days.append(day)
    result.days.sort()
    return result


def read_silver(dataset: str, days: list[date]) -> pl.DataFrame:
    """Đọc các partition silver của những ngày đã cho (bỏ qua ngày chưa có)."""
    frames = [
        df
        for day in days
        if (df := storage.read_parquet(storage.silver_partition_path(dataset, day))) is not None
    ]
    if not frames:
        return pl.DataFrame(schema=silver_schema(dataset))
    return pl.concat([conform(df, dataset) for df in frames])


def bronze_files_to_silver(paths: list[str]) -> dict[str, SilverWrite]:
    """Chuyển các file bronze vừa ghi sang silver. Trả kết quả ghi theo dataset."""
    frames: dict[str, list[pl.DataFrame]] = defaultdict(list)
    for path in paths:
        doc = storage.read_json(path)
        meta = doc["metadata"]
        dataset, _ = ENDPOINTS[meta["endpoint"]]
        frames[dataset].append(
            hourly_payload_to_frame(
                doc["response"],
                location_id=meta["location_id"],
                fetched_at=datetime.fromisoformat(meta["fetched_at"]),
                source=meta["endpoint"],
                value_columns=VALUE_COLUMNS[dataset],
            )
        )

    written = {}
    for dataset, dfs in frames.items():
        rows = clean(pl.concat(dfs), VALUE_COLUMNS[dataset])
        written[dataset] = merge_into_silver(dataset, rows) if rows.height else SilverWrite()
        log.info("silver/%s: %d dòng trong %d partition đã ghi", dataset,
                 written[dataset].rows, len(written[dataset].days))
    return written


def completeness(dataset: str, day: date) -> pl.DataFrame:
    """Số giờ có dữ liệu của mỗi tỉnh trong một ngày (mục tiêu: 24)."""
    df = storage.read_parquet(storage.silver_partition_path(dataset, day))
    if df is None:
        return pl.DataFrame(schema={"location_id": pl.String, "hours": pl.UInt32})
    return df.group_by("location_id").agg(pl.len().alias("hours")).sort("hours", "location_id")


def main() -> None:
    parser = argparse.ArgumentParser(description="Xem độ đầy đủ của silver")
    parser.add_argument("--report", type=date.fromisoformat, required=True, metavar="YYYY-MM-DD")
    args = parser.parse_args()
    for dataset in VALUE_COLUMNS:
        report = completeness(dataset, args.report)
        full = report.filter(pl.col("hours") == 24).height
        print(f"\n{dataset} {args.report}: {report.height} tỉnh có dữ liệu, {full} tỉnh đủ 24 giờ")
        missing = report.filter(pl.col("hours") < 24)
        if missing.height:
            print(missing)


if __name__ == "__main__":
    main()
