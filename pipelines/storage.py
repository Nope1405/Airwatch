"""Mọi thao tác đọc/ghi data lake đều đi qua module này.

LAKE_PATH là thư mục local (máy không Docker) hoặc s3://lake (MinIO trong Docker, hay S3).
Hai nhánh có cùng hành vi; extract/transform không biết lake nằm ở đâu.
  - Local: ghi file tạm rồi đổi tên, để lỗi giữa chừng không làm hỏng partition cũ.
  - S3: một lần PUT đã là nguyên tử (object cũ giữ nguyên tới khi object mới ghi xong).

Quy ước đường dẫn (docs/decisions.md D2):
  bronze/<endpoint>/fetch_date=YYYY-MM-DD/<location_id>_<YYYYMMDDTHHMMSSZ>.json
  silver/<dataset>/date=YYYY-MM-DD/part-0.parquet
"""

from __future__ import annotations

import fnmatch
import io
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


def _s3():
    """Kết nối object storage; fsspec tự tái sử dụng instance cùng tham số."""
    import s3fs  # import muộn: chạy local thì không cần

    s = get_settings()
    return s3fs.S3FileSystem(
        key=s.aws_access_key_id or None,
        secret=s.aws_secret_access_key or None,
        endpoint_url=s.s3_endpoint_url or None,
        client_kwargs={"region_name": s.aws_region},
        use_listings_cache=False,  # lake thay đổi liên tục; không dùng danh sách cũ
    )


def _local(path: str) -> Path:
    if _is_remote(path):
        raise ValueError(f"Không phải đường dẫn local: {path}")
    return Path(path)


def _remote_url(key: str) -> str:
    """s3fs trả 'bucket/key' khi liệt kê; thêm lại scheme để khớp đường dẫn đã ghi."""
    return key if "://" in key else f"s3://{key}"


def write_json(path: str, payload: dict[str, Any]) -> str:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if _is_remote(path):
        _s3().pipe(path, data)
        return path
    p = _local(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return path


def read_json(path: str) -> dict[str, Any]:
    if _is_remote(path):
        return json.loads(_s3().cat(path).decode("utf-8"))
    return json.loads(_local(path).read_text(encoding="utf-8"))


def list_files(prefix: str, pattern: str = "*") -> list[str]:
    """Mọi file dưới prefix (đệ quy) có tên khớp pattern, đã sắp xếp."""
    if _is_remote(prefix):
        fs = _s3()
        if not fs.exists(prefix):
            return []
        names = (k for k in fs.find(prefix) if fnmatch.fnmatch(k.rsplit("/", 1)[-1], pattern))
        return sorted(_remote_url(k) for k in names)
    base = _local(prefix)
    if not base.exists():
        return []
    return sorted(p.as_posix() for p in base.rglob(pattern) if p.is_file())


def write_parquet(df: pl.DataFrame, path: str) -> str:
    if _is_remote(path):
        buf = io.BytesIO()
        df.write_parquet(buf)
        _s3().pipe(path, buf.getvalue())
        return path
    # Local: ghi file tạm rồi đổi tên, lỗi giữa chừng thì partition cũ vẫn nguyên vẹn
    p = _local(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    df.write_parquet(tmp)
    os.replace(tmp, p)
    return path


def read_parquet(path: str) -> pl.DataFrame | None:
    if _is_remote(path):
        fs = _s3()
        return pl.read_parquet(io.BytesIO(fs.cat(path))) if fs.exists(path) else None
    p = _local(path)
    return pl.read_parquet(p) if p.exists() else None


def ensure_lake() -> str:
    """Tạo bucket của lake nếu chưa có (Docker: chạy một lần ở service khởi tạo).

    Lake local thì tạo thư mục. Dùng botocore thay vì s3fs.mkdir vì s3fs gửi LocationConstraint
    theo region, và S3 từ chối LocationConstraint=us-east-1.
    """
    root = lake_root()
    if not _is_remote(root):
        Path(root).mkdir(parents=True, exist_ok=True)
        return root
    import botocore.session  # có sẵn qua s3fs -> aiobotocore

    s = get_settings()
    bucket = root.split("://", 1)[1].split("/", 1)[0]
    client = botocore.session.get_session().create_client(
        "s3",
        endpoint_url=s.s3_endpoint_url or None,
        aws_access_key_id=s.aws_access_key_id or None,
        aws_secret_access_key=s.aws_secret_access_key or None,
        region_name=s.aws_region,
    )
    existing = {b["Name"] for b in client.list_buckets().get("Buckets", [])}
    if bucket not in existing:
        client.create_bucket(Bucket=bucket)
    return root


if __name__ == "__main__":
    print(f"Lake sẵn sàng: {ensure_lake()}")
