"""Mọi thao tác đọc/ghi data lake đều đi qua module này.

Hôm nay lake là thư mục local. Ở GĐ 4 đổi LAKE_PATH=s3://lake (MinIO) thì chỉ cần
bổ sung nhánh object storage ở đây; extract/transform không phải sửa.

Quy ước đường dẫn (docs/decisions.md D2):
  bronze/<endpoint>/fetch_date=YYYY-MM-DD/<location_id>_<YYYYMMDDTHHMMSSZ>.json
  silver/<dataset>/date=YYYY-MM-DD/part-0.parquet
"""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import polars as pl

from pipelines.config import PROJECT_ROOT, get_settings


def _is_remote(path: str) -> bool:
    return "://" in path


def lake_root() -> str:
    root = get_settings().lake_path
    if _is_remote(root):
        return root.rstrip("/")
    p = Path(root)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    return p.resolve().as_posix()


def join(*parts: str) -> str:
    return "/".join(str(p).strip("/") if i else str(p).rstrip("/") for i, p in enumerate(parts))


def _require_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        raise ValueError("Thời điểm phải có timezone (dùng UTC).")
    return ts.astimezone(UTC)


def bronze_path(
    endpoint: str, location_id: str, fetched_at: datetime, tag: str | None = None
) -> str:
    """`tag` phân biệt nhiều lần gọi trong cùng một giây (ví dụ khoảng ngày khi backfill)."""
    ts = _require_utc(fetched_at)
    name = f"{location_id}_{ts:%Y%m%dT%H%M%SZ}" + (f"_{tag}" if tag else "") + ".json"
    return join(lake_root(), "bronze", endpoint, f"fetch_date={ts:%Y-%m-%d}", name)


def silver_partition_path(dataset: str, day: date) -> str:
    return join(lake_root(), "silver", dataset, f"date={day:%Y-%m-%d}", "part-0.parquet")


def _local(path: str) -> Path:
    if _is_remote(path):
        # TODO (GĐ 4): hỗ trợ s3:// cho MinIO/S3 (fsspec + s3fs, hoặc storage_options của Polars)
        raise NotImplementedError(f"Chưa hỗ trợ object storage: {path}")
    return Path(path)


def write_json(path: str, payload: dict[str, Any]) -> str:
    p = _local(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def read_json(path: str) -> dict[str, Any]:
    return json.loads(_local(path).read_text(encoding="utf-8"))


def list_files(prefix: str, pattern: str = "*") -> list[str]:
    base = _local(prefix)
    if not base.exists():
        return []
    return sorted(p.as_posix() for p in base.rglob(pattern) if p.is_file())


def write_parquet(df: pl.DataFrame, path: str) -> str:
    """Ghi file tạm rồi đổi tên: nếu đang ghi mà lỗi thì partition cũ vẫn nguyên vẹn."""
    p = _local(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    df.write_parquet(tmp)
    os.replace(tmp, p)
    return path


def read_parquet(path: str) -> pl.DataFrame | None:
    p = _local(path)
    return pl.read_parquet(p) if p.exists() else None
