# syntax=docker/dockerfile:1
# Image chung cho pipeline, API, bot, dashboard và bước khởi tạo (decisions.md D19).
# Build từ gốc repo:  docker build -f docker/app.Dockerfile -t airwatch-app .
# Stage `test` thêm pytest để `make test` chạy bộ test ngay trong Docker.

FROM python:3.12-slim AS runtime

ENV PYTHONUTF8=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DBT_EXECUTABLE=/opt/dbt/bin/dbt

WORKDIR /app

# Thư viện trước, code sau: sửa code thì Docker không phải cài lại thư viện.
# dbt ở venv riêng như trên máy dev (decisions.md D7).
COPY requirements-runtime.lock.txt requirements-dbt.lock.txt ./
RUN pip install -r requirements-runtime.lock.txt \
 && python -m venv /opt/dbt \
 && /opt/dbt/bin/pip install -r requirements-dbt.lock.txt

RUN useradd --create-home --uid 10001 airwatch
COPY --chown=airwatch:airwatch . .
USER airwatch

EXPOSE 8000 8501
CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000"]


FROM runtime AS test
USER root
# Phiên bản lấy theo bản khoá của máy dev để Docker và máy dev chạy cùng một pytest
COPY requirements.lock.txt /tmp/
RUN pip install -c /tmp/requirements.lock.txt pytest "moto[server]" ruff && rm /tmp/requirements.lock.txt
USER airwatch
ENV REQUIRE_DB=1
CMD ["pytest", "-o", "addopts=", "-q", "-rs"]
