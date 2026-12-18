"""Pipeline theo giờ: extract -> silver -> load -> dbt build -> alerts.

Mỗi bước là một task chạy `python -m pipelines.tasks <bước>` trong venv của dự án
(AIRWATCH_PYTHON, xem docker/airflow.Dockerfile). Các bước trao kết quả cho nhau qua manifest
trong lake (runs/<run_ts>.json), nên retry một task không phải chạy lại từ đầu.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

PYTHON = os.environ.get("AIRWATCH_PYTHON", "python")
HOME = os.environ.get("AIRWATCH_HOME", "/opt/airwatch")

# Thời điểm cố định của lần chạy: chạy theo lịch là cuối khoảng dữ liệu, chạy tay là lúc bấm.
# Retry một task dùng lại đúng giá trị này, nên đọc đúng manifest của lần chạy.
RUN_TS = (
    "{{ (data_interval_end if data_interval_end is not none else dag_run.run_after)"
    ".isoformat() }}"
)


def step(task_id: str, args: str, **kwargs) -> BashOperator:
    return BashOperator(
        task_id=task_id,
        bash_command=f"{PYTHON} -m pipelines.tasks {args}",
        cwd=HOME,
        **kwargs,
    )


with DAG(
    dag_id="airwatch_hourly",
    description="Lấy dữ liệu Open-Meteo mỗi giờ, nạp kho, chạy dbt, gửi cảnh báo",
    schedule="10 * * * *",  # phút 10 mỗi giờ: Open-Meteo đã có số liệu giờ mới
    start_date=datetime(2026, 12, 1),
    catchup=False,  # giờ bị lỡ thì nạp bù bằng DAG airwatch_backfill
    max_active_runs=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "execution_timeout": timedelta(minutes=30),
    },
    tags=["airwatch"],
) as dag:
    extract = step("extract", f"extract --run-ts {RUN_TS}")
    silver = step("silver", f"silver --run-ts {RUN_TS}")
    load = step("load", f"load --run-ts {RUN_TS}")
    dbt_build = step("dbt_build", "dbt")
    # Không retry bước cảnh báo: tránh gửi trùng tin nhắn cho người đăng ký
    alerts = step("alerts", "alerts", retries=0)

    extract >> silver >> load >> dbt_build >> alerts
