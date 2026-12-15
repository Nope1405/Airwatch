# Kiến trúc AirWatch VN

## 1. Hai máy, một repo

```
 MÁY A (không Docker) – GĐ 0→3                   MÁY B (có Docker) – GĐ 4→5
 ┌──────────────────────────────┐                ┌──────────────────────────────┐
 │ venv + Postgres cài trực tiếp│   git push     │ git pull                     │
 │ + Windows Task Scheduler     │ ────────────►  │ docker compose up            │
 │ .env (localhost:5432)        │    GitHub      │ .env (host = tên service)    │
 │ data/lake (local)            │                │ LAKE_PATH = s3://lake (MinIO)│
 └──────────────────────────────┘                └──────────────────────────────┘
   Chỉ CODE đi qua Git. Không đi qua Git: .env, data/, .venv*
   Sang máy B thì chạy lại backfill (pipeline idempotent nên kết quả như nhau).
```

## 2. Luồng dữ liệu

```
 Open-Meteo (air-quality, forecast, archive)
        │ extract.py  (httpx + tenacity, giới hạn tốc độ)
        ▼
 BRONZE  bronze/<endpoint>/fetch_date=YYYY-MM-DD/<loc>_<ts>Z.json   (nguyên trạng)
        │ transform.py (Polars: duỗi mảng, ép kiểu, lọc lỗi, giữ bản mới nhất)
        ▼
 SILVER  silver/<dataset>/date=YYYY-MM-DD/part-0.parquet             (ghi đè partition)
        │ load.py (upsert ON CONFLICT)
        ▼
 airwatch_dwh:  staging ─dbt─► intermediate ─dbt─► dim_* / fct_* ─► mart_*
        │
 FastAPI ◄── Bot Telegram ◄── người dùng
 Job cảnh báo ──► airwatch_app (users, subscriptions, alerts_sent) ──► Telegram
```

## 3. Một lần chạy theo giờ (`pipelines/run.py` → sau này Airflow DAG)

```
extract ─► silver ─► load ─► dbt build ─► freshness OK? ─có─► alerts
   └── lỗi ở bất kỳ bước nào: dừng, log, exit code 1      └─không─► bỏ cảnh báo, báo lỗi
```

Mỗi bước log: tên bước, số dòng, thời gian chạy. Đây là nguồn số đo cho CV.

## 4. Logic cảnh báo (`should_alert`, hàm thuần, test bằng pytest)

```
AQI mới nhất ≥ ngưỡng?
 ├─ Không → kết thúc "đợt" (lần sau vượt lại thì được gửi)
 └─ Có → trong giờ yên tĩnh? ─ có → bỏ qua
           └─ không → đợt này đã có trong alerts_sent? ─ rồi → bỏ qua
                                                       └─ chưa → gửi + ghi alerts_sent
```

## 5. Data quality

| Kiểm tra | Ở đâu |
| --- | --- |
| unique `(location_id, observed_at)`, not_null, relationships → `dim_location` | dbt test |
| AQI và PM ≥ 0; độ ẩm 0–100 | dbt test |
| Đủ 24 giờ mỗi tỉnh mỗi ngày | dbt test (mức warn) |
| Dữ liệu mới nhất không cũ hơn 2 giờ | dbt source freshness, job cảnh báo kiểm tra lại |
| Số dòng silver bằng số dòng staging | load.py |
