# Nhật ký quyết định thiết kế

Mỗi quyết định một mục: **Quyết định · Lý do · Hệ quả**. Đổi ý thì thêm mục mới, không xoá mục cũ.

## D1 – Múi giờ: lưu UTC, hiển thị giờ Việt Nam
- **Quyết định:** Gọi API với `timezone=UTC`. Silver và DWH lưu `observed_at`, `fetched_at` kiểu `timestamptz` theo UTC. API, bot và dashboard đổi sang `Asia/Ho_Chi_Minh` khi hiển thị.
- **Lý do:** Không nhập nhằng; cách làm này giống nhau trên máy local, Docker và AWS. `Asia/Ho_Chi_Minh` là tên múi giờ đúng cho Việt Nam (cùng UTC+7 với `Asia/Bangkok`).
- **Hệ quả:** `dim_date` và `dim_hour` phải tính theo giờ Việt Nam (ví dụ cột `observed_at_local` trong dbt).

## D2 – Partition data lake
- **Quyết định:** Bronze chia theo **ngày lấy dữ liệu** (`fetch_date`, UTC); silver chia theo **ngày quan trắc** (`date` của `observed_at`, UTC).
- **Lý do:** Bronze phản ánh "đã lấy gì, khi nào". Silver phục vụ truy vấn theo thời gian thực tế và ghi đè được từng ngày.
- **Hệ quả:** Một lần lấy dữ liệu chạm vào nhiều partition silver (cả các ngày dự báo), nên `step_silver` phải xử lý lại tất cả các ngày bị ảnh hưởng.

## D3 – Khoá
- **Quyết định:** `(location_id, observed_at)` là khoá ở silver, staging và fact.
- **Hệ quả:** Upsert `ON CONFLICT (location_id, observed_at)`; dbt test unique trên cặp này.

## D4 – Chuẩn AQI
- **Quyết định:** Dùng `us_aqi` (US EPA) và 6 mức của US EPA; lời khuyên viết bằng tiếng Việt trong `dim_aqi_category`.

## D5 – Biến lấy về
- Không khí: `pm2_5, pm10, ozone, nitrogen_dioxide, sulphur_dioxide, carbon_monoxide, us_aqi`
- Thời tiết: `temperature_2m, relative_humidity_2m, precipitation, wind_speed_10m, wind_direction_10m`

## D6 – Cách gọi API
- **Hiện tại:** Mỗi tỉnh một request, retry với backoff, giới hạn `REQUESTS_PER_SECOND`.
- **Cần thử trong GĐ 0:** Gọi nhiều toạ độ trong một request (lat và lon cách nhau dấu phẩy), rồi ghi lại cấu trúc phản hồi và cách tính quota.

## D7 – Môi trường
- Python 3.12 trên mọi máy (Docker: `python:3.12-slim`). dbt dùng venv riêng `.venv-dbt`.
- Mọi cấu hình đi qua `.env` và `pipelines/config.py`; mọi đọc ghi lake đi qua `pipelines/storage.py`.
- `.gitattributes` ép đuôi dòng LF để tránh lỗi CRLF khi chạy trong container.

## D8 – Danh sách địa điểm
- **Quyết định:** 34 đơn vị hành chính cấp tỉnh sau sắp xếp 2025, mỗi tỉnh lấy toạ độ trung tâm hành chính (`dbt/airwatch/seeds/locations.csv`, dùng chung cho pipeline và `dbt seed`). `region` dùng mã không dấu: `Bac`, `Trung`, `Nam` (Tây Nguyên xếp vào `Trung`).
- **Việc cần làm:** Đối chiếu tên tỉnh và trung tâm hành chính với nguồn chính thức, rồi đánh dấu đã kiểm tra tại đây. Toạ độ là giá trị gần đúng đến cấp thành phố.

---
Các quyết định dưới đây chốt ở đầu GĐ 1 (2026-12-16), dựa trên bằng chứng trong `docs/data_exploration.md`.

## D9 – Gọi 34 tỉnh trong một request (thay D6)
- **Quyết định:** Mỗi endpoint gọi một request chứa cả 34 toạ độ. Phản hồi là danh sách cùng thứ tự gửi đi; ghép `location_id` theo thứ tự rồi **kiểm tra độ lệch toạ độ** (> 25 km thì coi là sai thứ tự và dừng). Bronze vẫn ghi **một file cho mỗi tỉnh**.
- **Lý do:** Ít HTTP request hơn 34 lần; quota vẫn tính theo số toạ độ nên không tiết kiệm lượt, nhưng giảm thời gian chạy và số lần có thể lỗi mạng. Phản hồi không có id tỉnh (data_exploration, Air Quality mục 6).
- **Hệ quả:** Một tỉnh lỗi thì cả request lỗi; retry ở cấp request.

## D10 – Nguồn và mô hình
- Không khí: `air-quality-api`, `domains=cams_global`, `cell_selection=land`.
- Thời tiết hằng giờ: Forecast API với **`models=ecmwf_ifs`** (ở Việt Nam trùng hoàn toàn với `best_match`, nhưng đặt tường minh để không đổi khi Open-Meteo đổi cách chọn).
- Backfill thời tiết: Archive API với **`models=era5`** (nhất quán cho phân tích dài hạn; Archive mặc định trộn cả dữ liệu dự báo).
- Cấu hình được qua `.env` (`AIR_QUALITY_DOMAIN`, `FORECAST_MODEL`, `ARCHIVE_MODEL`).

## D11 – Cửa sổ lấy dữ liệu mỗi giờ
- Không khí: `past_days=1`, `forecast_days=5` → lỡ vài giờ (máy tắt, API lỗi) thì lần sau tự lấy bù hôm qua.
- Thời tiết: `past_days=7`, `forecast_days=3` → phủ khoảng trễ ~6 ngày của ERA5 (data_exploration, Archive). Tổng 10 ngày < 2 tuần nên vẫn tính 1 lượt mỗi tỉnh.
- Quota mỗi giờ: 34 + 34 = 68 lượt → ~1.632 lượt/ngày.

## D12 – Silver: gộp tăng dần, giữ giá trị khác null mới nhất
- **Quyết định:** Mỗi lần chạy, các file bronze mới được chuyển thành bảng dài rồi **gộp vào partition silver của từng ngày** (đọc partition cũ + dữ liệu mới → khử trùng lặp → ghi đè cả partition, ghi file tạm rồi đổi tên).
- Khử trùng lặp theo `(location_id, observed_at)`: với **từng cột**, lấy **giá trị khác null** của dòng có độ ưu tiên nguồn cao nhất, rồi `fetched_at` mới nhất. Ưu tiên: `weather_archive` (2) > `weather_forecast` = `air_quality` (1).
- **Lý do:** Cuối chuỗi dự báo có các giờ null (data_exploration, Air Quality mục 2), không được ghi đè giá trị đã có bằng null. ERA5 phải thay dữ liệu dự báo khi có, để chuỗi lịch sử đồng nhất.
- **Hệ quả:** Chạy lại cùng dữ liệu cho ra đúng partition cũ (idempotent). Dòng mà mọi chỉ số đều null bị bỏ (ví dụ không khí trước 2022-08-04). Có cột `source` để biết dòng lấy từ đâu.

## D13 – Làm sạch giá trị
- Giá trị ngoài khoảng hợp lệ được đổi thành null (không bỏ cả dòng): nồng độ chất, AQI, lượng mưa, tốc độ gió ≥ 0; độ ẩm 0–100; hướng gió 0–360; nhiệt độ −60…60 °C.

## D14 – Backfill theo khối và tự giãn nhịp theo quota
- **Quyết định:** Backfill chia khoảng ngày thành các khối (mặc định 31 ngày), mỗi khối một request cho 34 tỉnh. Ước tính số lượt mỗi khối theo cách Open-Meteo đếm (`số tỉnh × max(1, số ngày/14) × max(1, số biến/10)`), rồi **nghỉ giữa các khối** để không vượt ~4.500 lượt/giờ (giới hạn 5.000). Có `--dry-run` để xem ước tính trước.
- Không khí bắt đầu sớm nhất `2022-08-04`.
- **Hệ quả:** Backfill toàn bộ (~7.800 lượt) không chạy xong trong một ngày cùng với lịch hằng giờ → chia theo khoảng ngày, chạy trong ≥ 2 ngày.

## D15 – Nạp silver vào kho: schema `raw`, upsert cả partition ngày
- **Quyết định:** `pipelines/load.py` nạp vào `airwatch_dwh.raw.air_quality_hourly` và `raw.weather_hourly`, cột giống silver, cộng `loaded_at`, khoá chính `(location_id, observed_at)`. Mỗi lần chạy, nạp lại **toàn bộ partition ngày vừa ghi** ở silver: COPY vào bảng tạm, rồi `INSERT ... ON CONFLICT DO UPDATE`.
- Sau khi nạp, **đối soát số dòng theo ngày** giữa silver và raw; lệch thì báo lỗi, pipeline dừng trước dbt.
- **Lý do:** Silver đã khử trùng lặp, nên raw chỉ cần là bản sao của silver. Nạp cả partition (vài nghìn dòng) đơn giản hơn tính phần chênh lệch, và luôn tự sửa nếu lần trước lỗi giữa chừng. Đặt tên `raw` (không phải `staging`) để khỏi trùng với lớp `staging` của dbt.
- Cấu hình database tách thành `POSTGRES_HOST/PORT/USER/PASSWORD` + tên database vì dbt cần từng thành phần; URL SQLAlchemy được dựng trong `config.py`.

## D16 – Mô hình dbt
- **Các lớp:** `staging` (view: đổi tên cột, thêm giờ Việt Nam, cờ `is_forecast`) → `intermediate` (ghép không khí với thời tiết) → `marts` (bảng: `dim_*`, `fct_*`, `mart_*`).
- **Grain** của `fct_air_quality_hourly`, `fct_weather_hourly`: một tỉnh trong một giờ UTC. Có cả giờ dự báo; các mart lịch sử chỉ lấy `observed_at <= now()`.
- **Ngày và giờ trong ngày** (`date_key`, `hour_of_day`) tính theo giờ Việt Nam (D1), vì người dùng nói "hôm nay", "7 giờ sáng" theo giờ địa phương. Test "đủ 24 giờ mỗi ngày" vẫn đếm theo ngày UTC, cho khớp partition silver.
- **Incremental:** hai bảng `fct_*` chỉ xử lý dòng raw có `loaded_at` mới hơn lần trước (`delete+insert` theo khoá). Các mart nhỏ (≤ vài trăm nghìn dòng) dựng lại toàn bộ mỗi giờ.
- **Mức AQI:** seed `aqi_categories.csv` theo 6 mức US EPA, kèm màu và lời khuyên tiếng Việt cho bot.
- **Test:** khoá duy nhất, khoá ngoại tới các dim, khoảng giá trị (macro `in_range`), giá trị cho phép, freshness của nguồn (cảnh báo sau 2 giờ, lỗi sau 6 giờ). Các test "đủ 24 giờ" và "mart_latest_aqi đủ 34 tỉnh" chỉ **cảnh báo**, vì thiếu dữ liệu là chuyện bình thường khi máy tắt; mọi test khác lỗi thì pipeline dừng.
- **Hạn chế đã biết:** Mùa khô/mưa dùng quy ước chung (tháng 11–4 là mùa khô); miền Trung lệch mùa nên phân tích theo mùa ở miền Trung cần đọc thận trọng.

## D17 – Cảnh báo: khi nào gửi, chống lặp, giờ yên tĩnh
- **Gửi khi** AQI mới nhất (giờ đã qua) **lớn hơn** ngưỡng của đăng ký. Ngưỡng mặc định 100, tức từ mức "Kém với nhóm nhạy cảm" trở lên.
- **Chống lặp:** đã cảnh báo thì chỉ gửi lại khi, kể từ giờ đã cảnh báo, AQI đã xuống ≤ ngưỡng ít nhất một giờ rồi vượt lại. Bảng `alerts_sent` có ràng buộc duy nhất `(subscription_id, observed_at)`, nên chạy job hai lần cùng giờ cũng không gửi trùng.
- **Giờ yên tĩnh** `[quiet_start_hour, quiet_end_hour)` theo giờ Việt Nam, mặc định 22h–6h, có thể qua nửa đêm; `start = end` là tắt. Trong giờ yên tĩnh chỉ **hoãn** (không ghi `alerts_sent`), hết giờ mà AQI vẫn cao thì gửi.
- **Dữ liệu cũ:** giờ quan trắc mới nhất cũ hơn 3 giờ thì không gửi (pipeline đã lỗi hoặc máy tắt), tránh cảnh báo theo số liệu sai thời điểm.
- **Người dùng chặn bot** (Telegram trả 403 hoặc "chat not found"): tắt đăng ký đó.
- Logic quyết định nằm trong hàm thuần `app/alerts/logic.decide`, unit test riêng; job chỉ đọc dữ liệu, gọi hàm, gửi và ghi.

## D18 – Phần ứng dụng (GĐ 3)
- `airwatch_app` do **Alembic** quản lý (`alembic upgrade head`). Giờ yên tĩnh lưu thành 2 cột giờ (`quiet_start_hour`, `quiet_end_hour`) thay cho một cột `quiet_hours`, để ràng buộc và truy vấn đơn giản.
- Huỷ đăng ký là **xoá mềm** (`is_active = false`), giữ lịch sử cho phân tích và CDC sau này. Một người một tỉnh chỉ có một dòng (`unique (user_id, location_id)`); đăng ký lại thì bật lại dòng cũ.
- API, bot và job cảnh báo **chỉ đọc** `marts` của kho, không đọc `raw` hay lake. Kết nối luôn đặt múi giờ phiên là UTC; API trả thời điểm dạng ISO 8601 có `Z`.
- Job cảnh báo gửi qua Telegram Bot API bằng HTTP, **không cần bot đang chạy**. Bot (long polling) chỉ để trả lời lệnh. Chưa có `TELEGRAM_BOT_TOKEN` thì job tự chạy thử, không gửi.
- Job cảnh báo lỗi không làm hỏng lần chạy pipeline (dữ liệu đã cập nhật xong), chỉ ghi log.

## D19 – Docker và Airflow (GĐ 4)
- **Một image cho mọi phần Python** (`docker/app.Dockerfile`): init, API, dashboard, bot cùng một image, khác lệnh chạy. Thư viện cài từ bản khoá `requirements-runtime.lock.txt` (tạo bằng `uv pip compile --universal`, dùng được cả Windows lẫn Linux), dbt ở venv riêng `/opt/dbt` như D7.
- **Lake là object storage S3**: `LAKE_PATH=s3://lake`, đọc ghi qua `s3fs` trong `pipelines/storage.py`. Nhánh local giữ nguyên cho máy không Docker. Ghi lên S3 là một lần PUT nên đã nguyên tử, không cần file tạm như nhánh local.
- **RustFS thay MinIO**: từ cuối năm 2025 MinIO ngừng phát hành image cộng đồng trên Docker Hub (`minio/minio` không còn trên Docker Hub), nên dùng RustFS, cũng tương thích S3 và mã nguồn mở. Code chỉ nói giao thức S3 (`S3_ENDPOINT_URL`), đổi sang MinIO, Garage hay AWS S3 không phải sửa code.
- **Airflow 3, LocalExecutor**: một máy, vài task mỗi giờ thì không cần Celery và Redis. Code AirWatch chạy trong venv riêng trong image Airflow (`AIRWATCH_PYTHON`), task gọi `python -m pipelines.tasks <bước>`: thư viện dự án không xung đột với thư viện của Airflow, và cùng một lệnh chạy được ngoài Airflow.
- **Trao kết quả giữa các task bằng manifest trong lake** (`runs/<run_ts>.json`), không dùng XCom: danh sách file bronze có thể dài, và manifest để lại dấu vết kiểm tra được. `run_ts` cố định cho mỗi DAG run, nên retry một task cho đúng kết quả cũ.
- `make up` không cần `.env`: mọi biến có mặc định cho dev, `docker-compose.yml` ghi đè các biến trỏ `localhost`. CI dựng cả stack, chạy test trong container và chạy thử `airwatch_hourly` từ đầu tới cuối.
