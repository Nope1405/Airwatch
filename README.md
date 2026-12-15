# AirWatch VN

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

- [ ] **GĐ 0** – Chuẩn bị, khám phá dữ liệu, `seeds/locations.csv`
- [ ] **GĐ 1** – Extract, bronze → silver, backfill, chạy theo giờ
- [ ] **GĐ 2** – DWH, dbt, data quality, dashboard
- [ ] **GĐ 3** – FastAPI, bot Telegram, job cảnh báo
- [ ] **GĐ 4** – Docker Compose, MinIO, Airflow
- [ ] **GĐ 5** – CI/CD, monitoring, hoàn thiện

## Cài đặt (Windows, không Docker)

Yêu cầu: Python 3.12, Git, PostgreSQL (16+).

```powershell
git clone https://github.com/Nope1405/Airwatch.git
cd Airwatch
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pre-commit install
Copy-Item .env.example .env   # rồi điền mật khẩu database
```

Tạo database (psql với user `postgres`):

```sql
CREATE USER airwatch WITH PASSWORD '...';
CREATE DATABASE airwatch_dwh  OWNER airwatch;
CREATE DATABASE airwatch_app  OWNER airwatch;
CREATE DATABASE airwatch_test OWNER airwatch;
```

dbt dùng venv riêng: `python -m venv .venv-dbt` → kích hoạt → `pip install dbt-postgres`.

Chạy test: `pytest` · Kiểm tra code: `ruff check .`

## Cấu trúc thư mục

```
pipelines/      Phần DE: config, storage, extract, transform, load, backfill, run
dbt/airwatch/   Model staging → intermediate → marts, seeds, tests
app/            Phần SE (GĐ 3): api, bot, alerts, migrations, tests
dashboard/      Streamlit
seeds/          locations.csv (34 tỉnh thành)
docs/           decisions.md, data_exploration.md, architecture.md
notebooks/      Khám phá dữ liệu
docker/         (GĐ 4) Dockerfile, docker-compose
data/           Data lake local – không commit
```
