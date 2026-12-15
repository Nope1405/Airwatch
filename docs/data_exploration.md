# Khám phá dữ liệu (GĐ 0)

Notebook: `notebooks/01_explore.ipynb`. Mỗi mục ghi rõ nguồn:
**(docs)** = trang tài liệu Open-Meteo, **(notebook ô N)** = tự kiểm chứng bằng cách gọi API.
Một mục chỉ coi là xong khi có câu trả lời kèm bằng chứng.

Tài liệu tham khảo: <https://open-meteo.com/en/docs/air-quality-api> (đọc ngày 2026-12-15).

## Air Quality API

### Nguồn dữ liệu (docs)
- Domain dùng cho Việt Nam: **`cams_global`** (CAMS Global Atmospheric Composition Forecasts).
  `cams_europe` chỉ phủ châu Âu. Mặc định `domains=auto` kết hợp cả hai; hai domain không liên kết với nhau nên dự báo có thể khác nhau.
- Độ phân giải không gian: **0,4° (~45 km)**. Tài liệu dự án ghi "vài km" là sai (đó là thông số của CAMS Europe: 0,1°, ~11 km).
- Độ phân giải thời gian gốc: **3 giờ** một bước. API vẫn trả theo giờ, nên giá trị giữa các bước nhiều khả năng là nội suy → kiểm chứng ở dưới.
- Tần suất cập nhật mô hình: **mỗi 12 giờ**.
- Độ dài dự báo: **5 ngày**.
- Dữ liệu có từ: **tháng 8/2022**.
- **Hệ quả thiết kế:** backfill không khí bắt đầu được từ `2022-08-01`. README, bot và dashboard phải ghi rõ đây là dữ liệu mô hình độ phân giải ~45 km, không phải số đo trạm.

### Biến và đơn vị (docs)
| Biến | Đơn vị | Ghi chú |
| --- | --- | --- |
| `pm2_5`, `pm10` | μg/m³ | Giá trị tức thời |
| `carbon_monoxide`, `nitrogen_dioxide`, `sulphur_dioxide`, `ozone` | μg/m³ | Giá trị tức thời |
| `us_aqi` (và `us_aqi_pm2_5`, `us_aqi_pm10`, …) | chỉ số US AQI | Xem cách tính bên dưới |
| `european_aqi` (và các chỉ số con) | chỉ số European AQI | Không dùng (D4) |
| `dust`, `aerosol_optical_depth`, `uv_index` | μg/m³ / không đơn vị / chỉ số | Có sẵn, chưa dùng |

### Cách tính US AQI (docs)
- PM2.5, PM10: **trung bình trượt 24 giờ trước đó**. CO: trung bình 8 giờ.
- O3: lấy chỉ số cao hơn giữa giá trị theo giờ và trung bình 8 giờ. SO2: lấy chỉ số cao hơn giữa giá trị theo giờ và trung bình 24 giờ. NO2: giá trị theo giờ.
- AQI tổng = **chỉ số cao nhất trong 6 chất**, có thể vượt 500. Giá trị được nội suy giữa các ngưỡng.
- **Hệ quả thiết kế:** `us_aqi` thay đổi chậm hơn PM2.5 theo giờ (vì là trung bình 24 giờ), nên cảnh báo dựa trên `us_aqi` sẽ ít bị "nhảy" hơn. Dùng `us_aqi` có sẵn, không tự tính lại.

### Tham số API (docs)
- `timezone`: mặc định **GMT** → khớp D1 (lưu UTC). Có `auto` hoặc tên múi giờ IANA.
- `past_days`: 0–92 (mặc định 0). `forecast_days`: 0–7 (mặc định 5).
- `start_date` / `end_date` (`yyyy-mm-dd`), hoặc `start_hour` / `end_hour` (`yyyy-mm-ddThh:mm`).
- Mốc thời gian mặc định: dữ liệu luôn bắt đầu từ **0:00 hôm nay** (theo `timezone`).
- **Nhiều toạ độ trong một request:** được, ví dụ `latitude=21.02,10.78&longitude=105.84,106.70`. Phản hồi JSON là một **danh sách**, mỗi phần tử ứng với một toạ độ.
- `cell_selection`: `land` / `sea` / `nearest`. Trang tài liệu không thống nhất về giá trị mặc định (bảng ghi `nearest`, phần mô tả ghi `land`) → nên đặt tường minh `cell_selection=land`.
- `apikey`: chỉ cần cho mục đích thương mại.

### Cần tự kiểm chứng (notebook)
- [ ] Một lần gọi mặc định trả bao nhiêu dòng `hourly.time`, từ giờ nào đến giờ nào?
- [ ] Gọi lại sau 1 giờ, giá trị của **cùng một giờ** có đổi không? Gọi lại sau ~12 giờ thì sao? Đổi bao nhiêu?
- [ ] Vẽ PM2.5 Hà Nội theo giờ: có thấy dạng bậc hoặc nội suy theo bước 3 giờ không?
- [ ] `start_date=2022-08-01` cho Hà Nội có trả dữ liệu thật không? Ngày sớm nhất có giá trị khác null là ngày nào?
- [ ] Có giá trị null hoặc âm không? Ở giờ nào, biến nào?
- [ ] Gọi 2 toạ độ trong một request: cấu trúc JSON trả về cụ thể ra sao (key nào chứa toạ độ thật đã chọn)?
- [ ] `latitude`/`longitude` trong phản hồi lệch bao nhiêu so với toạ độ đã gửi (do lưới ~45 km)? Có 2 tỉnh nào rơi vào cùng ô lưới không?
- [ ] Quota: gọi nhiều toạ độ hoặc nhiều biến thì được tính là bao nhiêu lượt? (Trang docs không ghi → xem <https://open-meteo.com/en/pricing> và điều khoản sử dụng.)

## Forecast API – thời tiết hiện tại và dự báo

Tài liệu: <https://open-meteo.com/en/docs> (đọc ngày 2026-12-15). Endpoint: `https://api.open-meteo.com/v1/forecast`.

### Biến và đơn vị (docs)
| Biến | Đơn vị mặc định | Kiểu giá trị |
| --- | --- | --- |
| `temperature_2m` | °C | Tức thời |
| `relative_humidity_2m` | % | Tức thời |
| `precipitation` | mm | **Tổng của giờ trước đó** (mưa + mưa rào + tuyết) |
| `rain` | mm | Tổng của giờ trước đó (chỉ mưa lỏng) |
| `wind_speed_10m` | **km/h** | Tức thời |
| `wind_direction_10m` | ° | Tức thời |
| `wind_gusts_10m` | km/h | **Giá trị lớn nhất của giờ trước đó** (chưa dùng) |

- Đổi đơn vị bằng `temperature_unit`, `wind_speed_unit` (`kmh` / `ms` / `mph` / `kn`), `precipitation_unit`.
- **Hệ quả thiết kế:**
  - `precipitation` tại mốc `10:00` là lượng mưa từ 09:00 đến 10:00. Khi join với AQI cùng `observed_at` cần nhớ điều này. Ghi vào `decisions.md`.
  - Chốt một đơn vị gió (ví dụ giữ km/h mặc định) và dùng thống nhất cho cả Forecast lẫn Archive.

### Tham số (docs)
- `models`: mặc định **best match**. Open-Meteo kết hợp các mô hình phù hợp nhất cho toạ độ. Nền là ba mô hình toàn cầu DWD ICON, NOAA GFS, ECMWF IFS; mô hình khu vực độ phân giải cao được ưu tiên nếu toạ độ nằm trong vùng phủ (châu Âu, Bắc Mỹ, Nhật Bản…). **Việt Nam thuộc nhóm "Everywhere else → Global models only"**: chỉ có ICON + GFS + IFS, không có mô hình khu vực → không bắt được hiện tượng rất cục bộ (mưa rào cấp quận).
- [ ] (notebook) So `best_match` với `models=ecmwf_ifs` cho Hà Nội; chênh lệch nhỏ thì giữ `best_match`, ghi lý do vào `decisions.md`.
- Các API theo quốc gia (MeteoSwiss, JMA…) không cần dùng: MeteoSwiss không phủ Việt Nam; JMA chỉ có GSM (~55 km, bước 6 giờ) cho Việt Nam.
- `forecast_days`: 0–16 (mặc định 7). `past_days`: 0–92 (mặc định 0). Mặc định trả **168 giờ, bắt đầu từ 0:00 hôm nay**.
- `timezone`: mặc định GMT. `cell_selection`: mặc định `land`.
- Nhiều toạ độ trong một request: được (JSON trả về danh sách).
- Muốn lấy lại **đúng các bản dự báo đã phát hành trong quá khứ** (để đánh giá độ chính xác dự báo) thì dùng Historical Forecast API hoặc Single Runs API, không dùng Archive. Đây là hướng mở rộng cho GĐ 5.

### Cần tự kiểm chứng (notebook)
- [ ] Một lần gọi mặc định trả bao nhiêu dòng; giá trị đầu tiên (00:00 UTC hôm nay) có đủ hay bị null?
- [ ] Gọi lại sau 1 giờ, giá trị của cùng một giờ có đổi không?
- [ ] Toạ độ trong phản hồi lệch bao nhiêu so với toạ độ đã gửi?

## Historical Weather API (Archive) – dùng cho backfill

Tài liệu: <https://open-meteo.com/en/docs/historical-weather-api> (đọc ngày 2026-12-15). Endpoint: `https://archive-api.open-meteo.com/v1/archive`.

### Nguồn dữ liệu (docs)
Dữ liệu tái phân tích (reanalysis): kết hợp quan trắc trạm, máy bay, phao, radar, vệ tinh với mô hình để lấp chỗ trống.

| Dataset | Độ phân giải | Bước thời gian | Có dữ liệu | Cập nhật |
| --- | --- | --- | --- | --- |
| ECMWF IFS | 9 km | 1 giờ | 2017 → nay | Mỗi 6 giờ, không trễ |
| ERA5 | 0,25° (~25 km) | 1 giờ | 1940 → nay | Hằng ngày, **trễ 5 ngày** |
| ERA5-Land | 0,1° (~11 km) | 1 giờ | 1950 → nay | Hằng ngày, trễ 5 ngày |
| ERA5-Ensemble | 0,5° (~55 km) | 3 giờ | 1940 → nay | Hằng ngày, trễ 5 ngày |
| ECMWF IFS Assimilation Long-Window | 9 km | 6 giờ | 2024 → nay | Hằng ngày, trễ 2 ngày |
| CERRA | 5 km | 1 giờ | 1985 → 6/2021 | Chỉ châu Âu, không dùng |

- Tài liệu khuyên: phân tích xu hướng dài hạn thì **chỉ dùng ERA5 hoặc ERA5-Land**, để dữ liệu nhất quán, không bị thay đổi do các lần nâng cấp mô hình.
- ERA5-Land chỉ tập trung vào biến bề mặt (nhiệt độ, độ ẩm, đất). Gió và bức xạ lấy từ ERA5. Mô hình "ERA5-Seamless" ghép hai nguồn này.

### Tham số (docs)
- `start_date`, `end_date` (`yyyy-mm-dd`): **bắt buộc**.
- `timezone`: mặc định GMT. `cell_selection`: mặc định `land`. Đơn vị mặc định giống Forecast (°C, km/h, mm).
- `precipitation`: tổng của giờ trước đó, độ chính xác 0,1 mm → **cùng quy ước với Forecast API**.
- Nhiều toạ độ trong một request: được.
- Dữ liệu của hôm qua thì dùng `past_days` của Forecast API (Archive trễ vài ngày).

### Hệ quả thiết kế (đề xuất, chờ chốt vào `decisions.md`)
- Backfill thời tiết bằng Archive, **cố định một mô hình** (ví dụ `models=era5_seamless` hoặc `era5`) để chuỗi dữ liệu nhất quán. Không để mặc định, vì có thể trộn các nguồn khác nhau.
- Archive trễ khoảng 5 ngày, nên vài ngày gần nhất phải lấy từ Forecast API (`past_days`). Silver thời tiết sẽ có hai nguồn → thêm cột `source` (`archive` / `forecast`); khi Archive có dữ liệu cho một giờ thì ưu tiên Archive.
- Backfill thời tiết nên bắt đầu cùng mốc với không khí (`2022-08-01`) để hai bảng fact khớp nhau khi phân tích tác động thời tiết.

### Cần tự kiểm chứng (notebook)
- [ ] Không truyền `models` thì phản hồi dùng mô hình nào? Giá trị khác bao nhiêu so với `models=era5`?
- [ ] Ngày gần nhất có dữ liệu thật (khác null) là ngày nào so với hôm nay?
- [ ] Gọi một lần cả năm cho một tỉnh: thời gian phản hồi và kích thước JSON?
- [ ] So 1 ngày cũ: Forecast `past_days` và Archive lệch nhau bao nhiêu (nhiệt độ, lượng mưa)?

## Kết luận cho thiết kế bronze/silver
- (docs) Mô hình cập nhật mỗi 12 giờ, nên gọi mỗi giờ phần lớn sẽ nhận lại dữ liệu y hệt. Vẫn giữ lịch gọi mỗi giờ (để bắt kịp bản cập nhật sớm và để luyện tính idempotent), nhưng cân nhắc chỉ ghi bronze khi nội dung khác lần trước → chờ kết quả kiểm chứng ở trên rồi chốt vào `decisions.md`.
-
