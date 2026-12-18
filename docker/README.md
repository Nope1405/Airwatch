# Chạy AirWatch VN bằng Docker (GĐ 4)

Một lệnh dựng toàn bộ hệ thống: PostgreSQL, data lake (object storage S3), API, dashboard,
Airflow, bot Telegram (khi có token) và Metabase (tuỳ chọn).

## Yêu cầu

- Docker Engine hoặc Docker Desktop, kèm **Docker Compose v2.24 trở lên** (`docker compose version`).
- RAM trống khoảng 4 GB (Airflow chiếm phần lớn), đĩa trống khoảng 10 GB.
- `make`. Linux và macOS có sẵn. Windows: dùng Git Bash hoặc WSL, hoặc gõ thẳng lệnh
  `docker compose ...` tương ứng trong [Makefile](../Makefile).

## Chạy lần đầu

```bash
git clone https://github.com/Nope1405/Airwatch.git
cd Airwatch
make up
```

Không cần tạo `.env`: mọi giá trị đều có mặc định cho máy dev. Lần đầu mất vài phút để build
image. Service `init` chạy một lần rồi thoát:

1. tạo bucket `lake`,
2. `alembic upgrade head` cho `airwatch_app`,
3. tạo các bảng `raw`,
4. `dbt build`.

| Địa chỉ | Là gì |
|---|---|
| http://localhost:8000/docs | API (FastAPI) |
| http://localhost:8501 | Dashboard (Streamlit) |
| http://localhost:8080 | Airflow, đăng nhập `admin` / `admin` |
| http://localhost:9001 | Console của lake. Tài khoản là `LAKE_ACCESS_KEY` / `LAKE_SECRET_KEY`, mặc định `airwatch` / `airwatch_dev_secret` |
| localhost:5433 | PostgreSQL. User `airwatch`, mật khẩu `POSTGRES_PASSWORD` (mặc định `airwatch_dev`). Dùng cổng 5433 để không trùng PostgreSQL cài sẵn trên máy |

DAG `airwatch_hourly` tự chạy ở phút 10 mỗi giờ. Muốn chạy ngay: `make hourly`. Kho còn trống nên
dashboard chưa có gì cho tới lần chạy đầu tiên. Có thể nạp lịch sử bằng backfill (xem bên dưới).

## Lệnh hằng ngày

| Lệnh | Việc |
|---|---|
| `make up` | Dựng hoặc cập nhật hệ thống (build lại image khi code đổi) |
| `make down` | Dừng, **giữ** dữ liệu |
| `make ps` / `make logs S=api` | Trạng thái / log của một service |
| `make test` | Chạy pytest trong Docker, với database `airwatch_test` |
| `make hourly` | Kích hoạt DAG theo giờ ngay lập tức |
| `make backfill START=2026-12-01 END=2026-12-07 DATASET=weather` | Nạp lại lịch sử |
| `make psql` | Mở psql vào kho `airwatch_dwh` |
| `make bi` | Bật thêm Metabase ở http://localhost:3000 |
| `make destroy` | **Xoá** container và toàn bộ dữ liệu (hỏi lại trước khi xoá) |

Có thể backfill bằng hai cách:

- Giao diện Airflow: DAG `airwatch_backfill` → Trigger, điền ngày đầu, ngày cuối, dataset.
- Lệnh `make backfill`.

Cả hai cách đều giữ giới hạn gọi API miễn phí của Open-Meteo như khi chạy không Docker.

## Bot Telegram

Điền `TELEGRAM_BOT_TOKEN=...` vào `.env` (copy từ `.env.example`), rồi chạy lại `make up`.
Makefile thấy có token sẽ tự bật thêm service `bot`. Job cảnh báo trong DAG theo giờ dùng cùng
token. Khi chưa có token, job chỉ chạy thử và không gửi tin.

**Không commit `.env`.**

## Đổi mật khẩu, cổng

Mọi giá trị đọc từ `.env`, xem phần Docker ở cuối `.env.example`:

- `POSTGRES_PASSWORD` chỉ có tác dụng khi volume PostgreSQL còn trống, tức là lần dựng đầu
  tiên. Đổi sau đó thì phải đổi trong PostgreSQL, hoặc `make destroy` rồi dựng lại.
- Mật khẩu PostgreSQL nằm trong URL kết nối của Airflow, nên chỉ dùng chữ, số, `-`, `_`. Không
  dùng `@ : / ? #`.
- Cổng trên máy host: `API_PORT`, `DASHBOARD_PORT`, `AIRFLOW_PORT`, `POSTGRES_HOST_PORT`,
  `LAKE_CONSOLE_PORT`, `METABASE_PORT`.

## Bên trong

| Service | Image | Ghi chú |
|---|---|---|
| `postgres` | `postgres:16-alpine` | Database `airwatch_dwh` (kho), `airwatch_app`, `airwatch_test`, `airflow`, `metabase` (tạo bởi [postgres/init.sql](postgres/init.sql)) |
| `lake` | `rustfs/rustfs` | Object storage tương thích S3, bucket `lake` (`LAKE_PATH=s3://lake`) |
| `init`, `api`, `dashboard`, `bot` | `airwatch-app` ([app.Dockerfile](app.Dockerfile)) | Python 3.12, cài từ `requirements-runtime.lock.txt`; dbt ở venv riêng `/opt/dbt` |
| `airflow-*` | `airwatch-airflow` ([airflow.Dockerfile](airflow.Dockerfile)) | Airflow 3, LocalExecutor. Code AirWatch nằm ở venv riêng để không xung đột thư viện với Airflow |
| `metabase` | `metabase/metabase` | Chỉ chạy khi bật profile `bi` |

Pipeline theo giờ trong Airflow gồm các task `extract → silver → load → dbt_build → alerts`.

- Mỗi task chạy `python -m pipelines.tasks <bước>`.
- Kết quả bước trước được truyền cho bước sau qua manifest `s3://lake/runs/<thời điểm>.json`.
- Retry một task không phải chạy lại cả chuỗi.

Lý do chọn RustFS thay vì MinIO: xem [docs/decisions.md](../docs/decisions.md), mục D19.

## Lỗi thường gặp

- **`init` thoát với lỗi**: `make logs S=init`. Lỗi `dbt build` trên kho rỗng thường là do sai
  mật khẩu PostgreSQL so với volume cũ (xem phần đổi mật khẩu).
- **Airflow báo lỗi import DAG**: `docker compose exec airflow-scheduler airflow dags list-import-errors`.
- **Cổng đã bị dùng**: đổi cổng trong `.env` (ví dụ `POSTGRES_HOST_PORT=5434`) rồi `make up`.
