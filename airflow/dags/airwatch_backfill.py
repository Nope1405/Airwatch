"""Nạp lại dữ liệu lịch sử theo khoảng ngày. Chạy tay: giao diện Airflow -> Trigger, điền tham số.

Gọi đúng CLI `python -m pipelines.backfill` như khi chạy không Docker, nên việc chia lô, tạm
nghỉ để không vượt giới hạn Open-Meteo miễn phí và `dbt build` cuối cùng đều giữ nguyên.
"""

from __future__ import annotations

import os
from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

PYTHON = os.environ.get("AIRWATCH_PYTHON", "python")
HOME = os.environ.get("AIRWATCH_HOME", "/opt/airwatch")
SKIPPED = 99  # mã thoát khi dataset không được chọn -> task hiện "skipped"

with DAG(
    dag_id="airwatch_backfill",
    description="Nạp lại chất lượng không khí / thời tiết trong một khoảng ngày",
    schedule=None,
    start_date=datetime(2026, 12, 1),
    catchup=False,
    max_active_runs=1,
    params={
        "start": Param("2026-12-01", type="string", format="date",
                       description="Ngày đầu (YYYY-MM-DD)"),
        "end": Param("2026-12-07", type="string", format="date",
                     description="Ngày cuối (YYYY-MM-DD), tính cả ngày này"),
        "datasets": Param(["air_quality", "weather"], type="array",
                          items={"type": "string", "enum": ["air_quality", "weather"]},
                          description="Dataset cần nạp"),
        "chunk_days": Param(31, type="integer", minimum=1, maximum=92,
                            description="Số ngày mỗi lần gọi API"),
    },
    tags=["airwatch"],
) as dag:
    previous = None
    for dataset in ("air_quality", "weather"):
        command = (
            f"{PYTHON} -m pipelines.backfill --dataset {dataset}"
            " --start {{ params.start }} --end {{ params.end }}"
            " --chunk-days {{ params.chunk_days }}"
        )
        task = BashOperator(
            task_id=f"backfill_{dataset}",
            bash_command=(
                "{% if '" + dataset + "' in params.datasets %}" + command
                + "{% else %}exit " + str(SKIPPED) + "{% endif %}"
            ),
            skip_on_exit_code=SKIPPED,
            cwd=HOME,
            # Chạy lần lượt để tổng số request mỗi giờ vẫn dưới hạn mức miễn phí
            trigger_rule="all_done",
        )
        if previous is not None:
            previous >> task
        previous = task
