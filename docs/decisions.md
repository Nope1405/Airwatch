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
- **Quyết định:** 34 đơn vị hành chính cấp tỉnh sau sắp xếp 2025, mỗi tỉnh lấy toạ độ trung tâm hành chính (`seeds/locations.csv`). `region` dùng mã không dấu: `Bac`, `Trung`, `Nam` (Tây Nguyên xếp vào `Trung`).
- **Việc cần làm:** Đối chiếu tên tỉnh và trung tâm hành chính với nguồn chính thức, rồi đánh dấu đã kiểm tra tại đây. Toạ độ là giá trị gần đúng đến cấp thành phố.
