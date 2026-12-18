# AirWatch VN

[![CI](https://github.com/Nope1405/Airwatch/actions/workflows/ci.yml/badge.svg)](https://github.com/Nope1405/Airwatch/actions/workflows/ci.yml)

Hệ thống theo dõi, phân tích và cảnh báo chất lượng không khí cho 34 tỉnh thành Việt Nam:
pipeline dữ liệu theo giờ → data lake (bronze/silver) → kho dữ liệu PostgreSQL + dbt →
REST API (FastAPI), bot Telegram gửi cảnh báo, và dashboard.

> **Dữ liệu: [Open-Meteo.com](https://open-meteo.com/)** (giấy phép CC BY 4.0).
> Số liệu chất lượng không khí đến từ **mô hình dự báo khí quyển** (Copernicus CAMS),
> **không phải số đo trực tiếp từ trạm quan trắc**.

## Kiến trúc

```
Open-Meteo ──extract──► BRONZE (JSON nguyên trạng + fetched_at)
                          │ Polars: duỗi mảng, ép kiểu, giữ bản mới nhất
                          ▼
                        SILVER (Parquet, khoá location_id + observed_at)
                          │ upsert
                          ▼
                        airwatch_dwh: staging ─dbt─► dim/fct ─► mart
                          │
              FastAPI ◄── Bot Telegram ◄── người dùng
              Job cảnh báo ──► airwatch_app (users, subscriptions, alerts_sent)
```

Chi tiết: [docs/architecture.md](docs/architecture.md) · Quyết định thiết kế: [docs/decisions.md](docs/decisions.md)

## Tiến độ

- [ ] **GĐ 0** – Chuẩn bị, khám phá dữ liệu, `locations.csv`
- [ ] **GĐ 1** – Extract, bronze → silver, backfill, chạy theo giờ
- [ ] **GĐ 2** – DWH, dbt, data quality, dashboard
- [ ] **GĐ 3** – FastAPI, bot Telegram, job cảnh báo
- [ ] **GĐ 4** – Docker Compose, lake S3, Airflow
- [ ] **GĐ 5** – CI/CD, monitoring, hoàn thiện

## Chạy bằng Docker

```bash
git clone https://github.com/Nope1405/Airwatch.git && cd Airwatch
make up
```

Dashboard http://localhost:8501 · API http://localhost:8000/docs · Airflow http://localhost:8080.
Hướng dẫn đầy đủ: [docker/README.md](docker/README.md).

## Cài đặt (Windows, không Docker)

Yêu cầu: Python 3.12, Git, PostgreSQL (16+).

```powershell
git clone https://github.com/Nope1405/Airwatch.git
cd Airwatch
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pre-commit install
Copy-Item .env.example .env   # rồi điền POSTGRES_PASSWORD
```

Tạo database (psql với user `postgres`):

```sql
CREATE USER airwatch WITH PASSWORD '...';
CREATE DATABASE airwatch_dwh  OWNER airwatch;
CREATE DATABASE airwatch_app  OWNER airwatch;
CREATE DATABASE airwatch_test OWNER airwatch;
```

dbt dùng venv riêng (không cần kích hoạt, pipeline tự tìm `.venv-dbt`):

```powershell
python -m venv .venv-dbt
.\.venv-dbt\Scripts\pip install -r requirements-dbt.txt
```

## Chạy

```powershell
python -m pipelines.run                      # extract → silver → nạp kho → dbt build
python -m pipelines.run --skip-warehouse     # chỉ lake
python -m pipelines.backfill --dataset air_quality --start 2022-08-04 --end 2026-12-15 --dry-run
.\scripts\dbt.ps1 build                      # chạy dbt riêng (tự nạp .env)
.\scripts\dbt.ps1 docs generate; .\scripts\dbt.ps1 docs serve
.\.venv\Scripts\streamlit run dashboard\app.py
```

### Ứng dụng (GĐ 3)

```powershell
alembic upgrade head                                     # tạo bảng airwatch_app
.\.venv\Scripts\uvicorn app.api.main:app --reload       # API, tài liệu tại http://localhost:8000/docs
python -m app.bot.main                                   # bot Telegram (cần TELEGRAM_BOT_TOKEN)
python -m app.alerts.job --dry-run                       # xem sẽ cảnh báo cho ai, không gửi
```

Tạo bot: nhắn **@BotFather** trên Telegram → `/newbot` → đặt tên → dán token vào `TELEGRAM_BOT_TOKEN` trong `.env`.
Pipeline mỗi giờ tự gửi cảnh báo sau `dbt build`; bot chỉ cần chạy để trả lời lệnh.

Chạy test: `pytest` (test với PostgreSQL thật dùng database `airwatch_test`, tự bỏ qua nếu chưa có `.env`) · Kiểm tra code: `ruff check .`

CI (GitHub Actions, `.github/workflows/ci.yml`) chạy mỗi lần push: ruff, pytest với PostgreSQL tạm, `alembic check`, `dbt build` trên kho rỗng.

## Cấu trúc thư mục

```
pipelines/      Phần DE: config, storage, extract, transform, load, backfill, run, tasks
dbt/airwatch/   Model staging → intermediate → marts, seeds (locations.csv 34 tỉnh, ngưỡng AQI), tests
app/            Phần SE (GĐ 3): api, bot, alerts, migrations, tests
dashboard/      Streamlit
scripts/        run_hourly.ps1, register_task.ps1, dbt.ps1
docs/           decisions.md, data_exploration.md, architecture.md
notebooks/      Khám phá dữ liệu
docker/         Dockerfile, script khởi tạo (docker-compose.yml, Makefile ở gốc repo)
airflow/dags/   DAG airwatch_hourly, airwatch_backfill
data/           Data lake local – không commit
```
