"""Load: upsert silver vào schema `raw` của airwatch_dwh (nguồn cho dbt, decisions.md D15).

Mỗi lần nạp lại TOÀN BỘ các partition ngày vừa ghi ở silver:
COPY vào bảng tạm -> INSERT ... ON CONFLICT (location_id, observed_at) DO UPDATE.
Sau khi nạp, đối soát số dòng silver và raw theo từng ngày (docs: data quality).
"""

from __future__ import annotations

import logging
from datetime import date

import polars as pl
from sqlalchemy import Engine, create_engine, text

from pipelines.config import get_settings
from pipelines.transform import KEY_COLUMNS, VALUE_COLUMNS, read_silver, silver_schema

log = logging.getLogger("airwatch.load")

RAW_SCHEMA = "raw"
RAW_TABLES = {"air_quality": "air_quality_hourly", "weather": "weather_hourly"}


class ReconciliationError(RuntimeError):
    """Số dòng silver và raw không khớp sau khi nạp."""


def get_engine(url: str | None = None) -> Engine:
    return create_engine(url or get_settings().dwh_url, pool_pre_ping=True)


def raw_table(dataset: str) -> str:
    return f"{RAW_SCHEMA}.{RAW_TABLES[dataset]}"


def ensure_raw_tables(engine: Engine) -> None:
    """Tạo schema raw và bảng nếu chưa có. Cột khớp silver + loaded_at."""
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {RAW_SCHEMA}"))
        for dataset in RAW_TABLES:
            value_cols = ",\n    ".join(f"{c} double precision" for c in VALUE_COLUMNS[dataset])
            conn.execute(text(f"""
CREATE TABLE IF NOT EXISTS {raw_table(dataset)} (
    location_id text NOT NULL,
    observed_at timestamptz NOT NULL,
    {value_cols},
    fetched_at timestamptz NOT NULL,
    source text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (location_id, observed_at)
)"""))


def upsert(engine: Engine, dataset: str, df: pl.DataFrame) -> int:
    """Upsert một DataFrame silver vào bảng raw. Trả số dòng đã gửi."""
    if df.is_empty():
        return 0
    table = raw_table(dataset)
    cols = list(silver_schema(dataset))
    col_list = ", ".join(cols)
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in cols if c not in KEY_COLUMNS)

    with engine.begin() as conn:
        pg = conn.connection.driver_connection  # psycopg connection, để dùng COPY
        with pg.cursor() as cur:
            cur.execute(f"CREATE TEMP TABLE tmp_load (LIKE {table} INCLUDING DEFAULTS) "
                        "ON COMMIT DROP")
            with cur.copy(f"COPY tmp_load ({col_list}) FROM STDIN") as copy:
                for row in df.select(cols).iter_rows():
                    copy.write_row(row)
            cur.execute(f"""
INSERT INTO {table} ({col_list})
SELECT {col_list} FROM tmp_load
ON CONFLICT (location_id, observed_at) DO UPDATE SET {updates}, loaded_at = now()""")
    return df.height


def reconcile(engine: Engine, dataset: str, silver: pl.DataFrame) -> None:
    """Số dòng mỗi ngày (UTC) ở raw phải bằng silver.

    Silver không bao giờ xoá dòng và mỗi lần nạp cả partition, nên hai bên phải khớp.
    """
    expected = (
        silver.group_by(pl.col("observed_at").dt.date().alias("day"))
        .agg(pl.len().alias("n"))
        .rows()
    )
    if not expected:
        return
    with engine.connect() as conn:
        actual = _count_by_day(conn, dataset, [d for d, _ in expected])
    mismatches = [
        f"{d.isoformat()}: silver {n}, raw {actual.get(d, 0)}"
        for d, n in sorted(expected)
        if actual.get(d, 0) != n
    ]
    if mismatches:
        raise ReconciliationError(f"{dataset}: silver và raw lệch: " + "; ".join(mismatches))


def _count_by_day(conn, dataset: str, days: list[date]) -> dict[date, int]:
    rows = conn.execute(
        text(f"""
SELECT (observed_at AT TIME ZONE 'UTC')::date AS day, count(*)
FROM {raw_table(dataset)}
WHERE (observed_at AT TIME ZONE 'UTC')::date = ANY(:days)
GROUP BY 1"""),
        {"days": days},
    ).all()
    return {day: n for day, n in rows}


def load_days(dataset: str, days: list[date], engine: Engine | None = None) -> int:
    """Nạp các partition silver của những ngày đã cho vào raw, rồi đối soát."""
    if not days:
        return 0
    engine = engine or get_engine()
    ensure_raw_tables(engine)
    silver = read_silver(dataset, days)
    n = upsert(engine, dataset, silver)
    reconcile(engine, dataset, silver)
    log.info("raw.%s: upsert %d dòng (%d ngày), đối soát khớp", RAW_TABLES[dataset], n, len(days))
    return n
