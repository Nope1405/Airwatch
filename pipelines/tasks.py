"""Từng bước của pipeline theo giờ chạy riêng: mỗi bước là một task Airflow (GĐ 4).

    python -m pipelines.tasks extract --run-ts 2026-12-18T05:00:00+00:00
    python -m pipelines.tasks silver  --run-ts 2026-12-18T05:00:00+00:00
    python -m pipelines.tasks load    --run-ts 2026-12-18T05:00:00+00:00
    python -m pipelines.tasks dbt
    python -m pipelines.tasks alerts

Bước sau đọc kết quả bước trước từ manifest trong lake: runs/<run_ts>.json. `run_ts` cố định
cho cả lần chạy (Airflow truyền thời điểm của DAG run), nên chạy lại một bước (retry) ghi
đúng các file cũ và cho cùng kết quả. Chạy cả chuỗi trong một tiến trình: pipelines.run.
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import UTC, date, datetime
from typing import Any

import httpx

from pipelines import storage
from pipelines.run import step_alerts, step_dbt, step_extract, step_load, step_silver
from pipelines.transform import SilverWrite

log = logging.getLogger("airwatch.tasks")


def parse_run_ts(value: str) -> datetime:
    ts = datetime.fromisoformat(value)
    if ts.tzinfo is None:
        raise ValueError("--run-ts phải có múi giờ, ví dụ 2026-12-18T05:00:00+00:00")
    return ts.astimezone(UTC).replace(microsecond=0)


def manifest_path(run_ts: datetime) -> str:
    return storage.join(storage.lake_root(), "runs", f"{run_ts:%Y%m%dT%H%M%SZ}.json")


def read_manifest(run_ts: datetime) -> dict[str, Any]:
    try:
        return storage.read_json(manifest_path(run_ts))
    except FileNotFoundError as exc:
        raise RuntimeError(f"Chưa có manifest của lần chạy {run_ts:%Y-%m-%dT%H:%M:%SZ}: "
                           "chạy bước extract trước") from exc


def _write_manifest(run_ts: datetime, manifest: dict[str, Any]) -> None:
    storage.write_json(manifest_path(run_ts), manifest)


def task_extract(run_ts: datetime, client: httpx.Client | None = None) -> dict[str, Any]:
    paths = step_extract(run_ts, client)
    manifest = {"run_ts": run_ts.isoformat(), "bronze": paths}
    _write_manifest(run_ts, manifest)
    log.info("extract: %d file bronze", len(paths))
    return manifest


def task_silver(run_ts: datetime) -> dict[str, Any]:
    manifest = read_manifest(run_ts)
    written = step_silver(manifest["bronze"])
    manifest["silver"] = {
        dataset: {"rows": w.rows, "days": sorted(d.isoformat() for d in w.days)}
        for dataset, w in written.items()
    }
    _write_manifest(run_ts, manifest)
    log.info("silver: %s", {k: v["rows"] for k, v in manifest["silver"].items()})
    return manifest


def task_load(run_ts: datetime) -> dict[str, Any]:
    manifest = read_manifest(run_ts)
    if "silver" not in manifest:
        raise RuntimeError("Manifest chưa có kết quả silver: chạy bước silver trước")
    silver = {
        dataset: SilverWrite(rows=info["rows"], days=[date.fromisoformat(d) for d in info["days"]])
        for dataset, info in manifest["silver"].items()
    }
    manifest["loaded"] = step_load(silver)
    _write_manifest(run_ts, manifest)
    log.info("load: %s", manifest["loaded"])
    return manifest


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["extract", "silver", "load", "dbt", "alerts"])
    parser.add_argument("--run-ts", type=parse_run_ts,
                        help="thời điểm lần chạy (có múi giờ); cần cho extract, silver, load")
    args = parser.parse_args(argv)
    if args.step in {"extract", "silver", "load"} and args.run_ts is None:
        parser.error(f"bước {args.step} cần --run-ts")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        if args.step == "extract":
            task_extract(args.run_ts)
        elif args.step == "silver":
            task_silver(args.run_ts)
        elif args.step == "load":
            task_load(args.run_ts)
        elif args.step == "dbt":
            step_dbt()
        else:
            log.info("alerts: %s", step_alerts())
    except Exception:
        log.exception("Bước %s lỗi", args.step)
        sys.exit(1)


if __name__ == "__main__":
    main()
