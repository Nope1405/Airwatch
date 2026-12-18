# syntax=docker/dockerfile:1
# Airflow 3 + code AirWatch. Code dự án chạy trong venv riêng (/opt/airwatch-venv) để thư viện
# của dự án không đụng thư viện của Airflow; dbt ở venv thứ ba như mọi nơi (decisions.md D7).
ARG AIRFLOW_VERSION=3.4.1
FROM apache/airflow:${AIRFLOW_VERSION}-python3.12

USER root
COPY requirements-runtime.lock.txt requirements-dbt.lock.txt /tmp/
RUN python -m venv /opt/airwatch-venv \
 && /opt/airwatch-venv/bin/pip install --no-cache-dir -r /tmp/requirements-runtime.lock.txt \
 && python -m venv /opt/dbt \
 && /opt/dbt/bin/pip install --no-cache-dir -r /tmp/requirements-dbt.lock.txt \
 && rm /tmp/requirements-*.lock.txt

# Code dự án; DAG đọc từ /opt/airflow/dags (compose gắn thư mục airflow/dags vào đó)
COPY --chown=airflow:root . /opt/airwatch
COPY --chown=airflow:root airflow/dags /opt/airflow/dags
# Airflow có thể chạy với UID khác (AIRFLOW_UID) nhưng luôn thuộc nhóm root: cho nhóm quyền ghi
# để dbt ghi được target/ và logs/
RUN chmod -R g+rwX /opt/airwatch

ENV AIRWATCH_HOME=/opt/airwatch \
    AIRWATCH_PYTHON=/opt/airwatch-venv/bin/python \
    DBT_EXECUTABLE=/opt/dbt/bin/dbt \
    PYTHONUTF8=1
USER airflow
