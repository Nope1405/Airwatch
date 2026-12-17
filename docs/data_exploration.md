# Khám phá dữ liệu (GĐ 0)

Notebook: `notebooks/01_explore.ipynb`. Mỗi mục ghi rõ nguồn:
**(docs)** = trang tài liệu Open-Meteo, **(notebook mục N)** = tự kiểm chứng bằng cách gọi API.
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
- **Hệ quả thiết kế:** backfill không khí bắt đầu từ `2022-08-04` (docs ghi 8/2022, nhưng thực tế trước ngày 04/8 toàn null, xem kiểm chứng bên dưới). README, bot và dashboard phải ghi rõ đây là dữ liệu mô hình độ phân giải ~45 km, không phải số đo trạm.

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
- [x] Một lần gọi mặc định trả bao nhiêu dòng `hourly.time`, từ giờ nào đến giờ nào?
  → **120 dòng** (5 ngày), từ `00:00 UTC` hôm nay đến `23:00 UTC` ngày thứ 5 (chạy ngày 2026-12-16: 16/12 00:00 → 20/12 23:00). Khớp docs. *(notebook mục 1)*
- [x] Gọi lại sau 1 giờ, giá trị của **cùng một giờ** có đổi không? Gọi lại sau ~12 giờ thì sao? Đổi bao nhiêu?
  → **Sau ~1 giờ: không đổi gì.** Snapshot notebook 07:20 UTC so với bronze 08:13 và 08:39 UTC ngày 16/12: 109–110 giờ chung, **0 giờ khác** ở cả 7 biến.
  → **Sau ~17 giờ** (08:39 UTC 16/12 → 01:37 UTC 17/12, đã qua ít nhất một lần cập nhật mô hình): 101–110/133 giờ chung bị đổi. `us_aqi` lệch trung bình 3,7, tối đa 9; PM2.5 lệch trung bình 2,3 µg/m³, tối đa 9,1. Phần lớn thay đổi nằm ở **các giờ dự báo**.
  Với các giờ **đã qua ở cả hai lần lấy** (≤ 16/12 08:00 UTC): chỉ **8 giờ gần nhất (16/12 00:00 → 07:00 UTC)** bị sửa, PM2.5 lệch tối đa 2,3, `us_aqi` tối đa 1. Các giờ của ngày 15/12 giữ nguyên.
  Chưa đo đúng mốc 12 giờ vì không có lần chạy nào trong đêm (chưa đăng ký lịch chạy). *(so trên bronze + snapshot `data/exploration/aq_ha_noi_20261217T013709Z.json`)*
  **Hệ quả:** (1) gọi mỗi giờ trong cùng một lần cập nhật mô hình thì nhận lại dữ liệu y hệt; (2) bản cập nhật mới sửa cả vài giờ vừa qua, nên phải lấy lại `past_days=1` và để giá trị mới ghi đè (D11, D12).
- [x] Vẽ PM2.5 Hà Nội theo giờ: có thấy dạng bậc hoặc nội suy theo bước 3 giờ không?
  → **Không thấy bậc, và không phải nội suy tuyến tính.** Trị tuyệt đối sai phân bậc hai trung bình gần như nhau ở mọi giờ: 0,78 (giờ UTC chia hết cho 3) / 0,87 / 0,81. Nếu là nội suy tuyến tính từ bước 3 giờ thì hai nhóm sau phải ≈ 0. Đường cong trơn. *(notebook mục 4)*
  Lưu ý: phép thử này **không loại trừ** nội suy dạng đường cong trơn (spline/Hermite) từ bước 3 giờ gốc mà docs ghi. Kết luận đúng: "không phải nội suy tuyến tính; có thể vẫn là nội suy trơn từ bước 3 giờ".
  **Hệ quả:** coi dữ liệu theo giờ là chuỗi liên tục, không cần resample về 3 giờ.
- [x] `start_date=2022-08-01` cho Hà Nội có trả dữ liệu thật không? Ngày sớm nhất có giá trị khác null là ngày nào?
  → API trả về bình thường (HTTP 200) nhưng toàn null trước **2022-08-04 00:00 UTC**; từ ngày đó đủ 24/24 giờ. *(notebook mục 5)*
  **Hệ quả:** mốc backfill không khí thực tế là `2022-08-04` (docs chỉ ghi "8/2022"); bỏ qua hoặc không ghi các dòng toàn null.
- [x] Có giá trị null hoặc âm không? Ở giờ nào, biến nào?
  → **Không có giá trị âm** (`ozone` thấp nhất 0,0). **Có null ở cuối chuỗi dự báo:** 11 giờ cuối (20/12 13:00 → 23:00 UTC) null ở cả 6 chất; `us_aqi` null 10 giờ (từ 14:00), vì giờ 13:00 vẫn tính được từ trung bình trượt. Thực tế chỉ có ~109 giờ dự báo dùng được. *(notebook mục 2)*
  **Hệ quả:** silver phải chấp nhận null; khi upsert **không ghi đè giá trị khác null bằng null**.
- [x] Gọi 2 toạ độ trong một request: cấu trúc JSON trả về cụ thể ra sao (key nào chứa toạ độ thật đã chọn)?
  → Thử với 34 toạ độ: phản hồi là **list 34 phần tử**, đúng thứ tự gửi đi. Mỗi phần tử có cấu trúc giống hệt khi gọi 1 toạ độ: `latitude`, `longitude` (toạ độ ô lưới thật đã chọn), `generationtime_ms`, `utc_offset_seconds`, `timezone`, `timezone_abbreviation`, `elevation`, `hourly_units`, `hourly`. **Không có id tỉnh** → phải ghép theo thứ tự. *(notebook mục 6)*
  **Hệ quả:** extract ghép `location_id` theo index (`zip(..., strict=True)`) và kiểm tra độ lệch toạ độ để phát hiện sai thứ tự.
- [x] `latitude`/`longitude` trong phản hồi lệch bao nhiêu so với toạ độ đã gửi (do lưới ~45 km)? Có 2 tỉnh nào rơi vào cùng ô lưới không?
  → Lệch **1,7–7,2 km** (Hà Nội ~5,7 km: gửi 21,0285, 105,8542 → nhận 21,0, 105,9). **Không có 2 tỉnh nào trùng ô.** *(notebook mục 1, 6)*
  Lưu ý: toạ độ trả về nằm trên lưới **0,1°**, không phải 0,4° như docs → API có lẽ nội suy lưới CAMS về 0,1°. Vì vậy hai tỉnh gần nhau vẫn có thể lấy từ cùng một ô 0,4° gốc dù toạ độ trả về khác nhau.
- [x] Quota: gọi nhiều toạ độ hoặc nhiều biến thì được tính là bao nhiêu lượt? (Trang docs không ghi → xem <https://open-meteo.com/en/pricing> và điều khoản sử dụng.)
  → (docs, pricing + terms, đọc ngày 2026-12-16) Bản miễn phí phi thương mại: **600 lượt/phút, 5.000/giờ, 10.000/ngày, 300.000/tháng**, tính theo IP. Một request thường là 1 lượt; **quá 10 biến hoặc quá 2 tuần cho một toạ độ thì tính nhiều lượt, đếm theo phân số** (ví dụ: 15 biến × 2 tuần = 1,5 lượt; 4 tuần = 3,0 lượt). Trang không nói rõ nhiều toạ độ được tính thế nào; công cụ tính trên trang có ô *Locations*, nên nhiều khả năng mỗi toạ độ được nhân thêm.
  **Ước tính (suy luận):** chạy mỗi giờ (34 tỉnh × 2 API) ≈ 1.600 lượt/ngày → an toàn. Backfill 2022-08 → nay (~1.600 ngày ≈ 115 khối 2 tuần × 34 tỉnh × 2 API) ≈ **7.800 lượt** → sát giới hạn 10.000/ngày, nên chia backfill ra ít nhất 2 ngày.
  Bắt buộc ghi nguồn theo CC BY 4.0, có link `https://open-meteo.com/` ở chỗ hiển thị dữ liệu.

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
- [x] (notebook) So `best_match` với `models=ecmwf_ifs` cho Hà Nội; chênh lệch nhỏ thì giữ `best_match`, ghi lý do vào `decisions.md`.
  → **Trùng khớp hoàn toàn**: 168/168 giờ, sai lệch 0 ở cả 5 biến, không null. *(notebook mục 7a)* Ở Việt Nam, `best_match` hiện chính là ECMWF IFS.
  **Đề xuất:** đặt tường minh `models=ecmwf_ifs`. Kết quả không đổi nhưng không bị ảnh hưởng nếu Open-Meteo đổi cách chọn `best_match`. → Đã chốt ở `decisions.md` D10.
- Các API theo quốc gia (MeteoSwiss, JMA…) không cần dùng: MeteoSwiss không phủ Việt Nam; JMA chỉ có GSM (~55 km, bước 6 giờ) cho Việt Nam.
- `forecast_days`: 0–16 (mặc định 7). `past_days`: 0–92 (mặc định 0). Mặc định trả **168 giờ, bắt đầu từ 0:00 hôm nay**.
- `timezone`: mặc định GMT. `cell_selection`: mặc định `land`.
- Nhiều toạ độ trong một request: được (JSON trả về danh sách).
- Muốn lấy lại **đúng các bản dự báo đã phát hành trong quá khứ** (để đánh giá độ chính xác dự báo) thì dùng Historical Forecast API hoặc Single Runs API, không dùng Archive. Đây là hướng mở rộng cho GĐ 5.

### Cần tự kiểm chứng (notebook)
- [x] Một lần gọi mặc định trả bao nhiêu dòng; giá trị đầu tiên (00:00 UTC hôm nay) có đủ hay bị null?
  → **168 dòng** (16/12 00:00 → 22/12 23:00 UTC). Giá trị lúc 00:00 có đủ cả 5 biến; **không có null** trong toàn bộ 168 giờ. *(notebook mục 7a)*
- [x] Gọi lại sau 1 giờ, giá trị của cùng một giờ có đổi không?
  → **Trong cùng một lần cập nhật mô hình: không đổi.** Bronze 08:13 và 08:39 UTC ngày 16/12: 240 giờ chung, 0 giờ khác ở cả 5 biến. Lưu ý: hai lần này chỉ cách nhau **26 phút**, chưa đo đúng 1 giờ.
  → **Sau ~17 giờ** (qua vài lần cập nhật 6 giờ/lần của ECMWF IFS): 96 giờ chung, nhiệt độ đổi ở 95 giờ (lệch trung bình 0,67 °C, tối đa 1,8), độ ẩm lệch tối đa 8 %, mưa tối đa 0,8 mm, gió tối đa 5,7 km/h.
  Với các giờ **đã qua ở cả hai lần lấy** (≤ 16/12 08:00 UTC): nhiệt độ đổi ở **cả 33 giờ** nhưng rất ít (trung bình 0,15 °C, tối đa 0,9); độ ẩm, mưa, gió chỉ đổi ở 1–3 giờ gần nhất. Nghĩa là Forecast API cũng sửa lại các giờ đã qua khi có bản mô hình mới. *(so trên bronze + snapshot `data/exploration/weather_ha_noi_20261217T013709Z.json`)*
  **Hệ quả:** giữ `past_days=7` và ghi đè theo lần lấy mới nhất (D11, D12); khi ERA5 có dữ liệu thì ERA5 thay thế hẳn.
- [x] Toạ độ trong phản hồi lệch bao nhiêu so với toạ độ đã gửi?
  → Hà Nội: gửi 21,0285, 105,8542 → nhận 21,05448, 105,898476, **lệch ~5,4 km** (khớp lưới IFS ~9 km). *(notebook mục 7a)*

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

### Hệ quả thiết kế (đã chốt ở `decisions.md` D10, D11, D12)
- Backfill thời tiết bằng Archive, **cố định một mô hình** (ví dụ `models=era5_seamless` hoặc `era5`) để chuỗi dữ liệu nhất quán. Không để mặc định, vì có thể trộn các nguồn khác nhau.
- Archive (`era5`) trễ **6 ngày** theo đo thực tế (docs ghi 5), nên ít nhất 7 ngày gần nhất phải lấy từ Forecast API (`past_days` ≥ 7). Silver thời tiết sẽ có hai nguồn → thêm cột `source` (`archive` / `forecast`); khi Archive có dữ liệu cho một giờ thì ưu tiên Archive.
- Backfill thời tiết nên bắt đầu cùng mốc với không khí (`2022-08-04`) để hai bảng fact khớp nhau khi phân tích tác động thời tiết.

### Cần tự kiểm chứng (notebook)
- [x] Không truyền `models` thì phản hồi dùng mô hình nào? Giá trị khác bao nhiêu so với `models=era5`?
  → Phản hồi không ghi tên mô hình. Theo bằng chứng thì **gần như chắc chắn là ECMWF IFS (9 km)**: có dữ liệu không trễ, và trùng khớp 100% với Forecast (mục 7e), mà Forecast lại trùng với `ecmwf_ifs` (mục 7a). *(suy luận)*
  So với `era5` trong tháng 7/2025 (744 giờ), **chênh lệch rõ**: nhiệt độ lệch trung bình 1,18 °C (tối đa 5,7); độ ẩm 4,5 % (tối đa 27); mưa 0,46 mm (tối đa 10,1); gió 2,3 km/h (tối đa 15,5); hướng gió 41° (tối đa 178°). *(notebook mục 7c)*
  **Hệ quả:** củng cố đề xuất cố định `models=era5` (hoặc `era5_seamless`) khi backfill; hai nguồn không thay thế được cho nhau.
- [x] Ngày gần nhất có dữ liệu thật (khác null) là ngày nào so với hôm nay?
  → Ngày chạy 2026-12-16: `era5` và `era5_land` có dữ liệu đến **2026-12-10 23:00 UTC → trễ 6 ngày** (docs ghi 5). Nếu không truyền `models`, dữ liệu kéo đến 2026-12-16 23:00 UTC, tức là **có cả các giờ trong tương lai** so với lúc gọi (07:20 UTC), nghĩa là Archive mặc định trộn cả dữ liệu dự báo. *(notebook mục 7b)*
  **Hệ quả:** phần nối sang Forecast phải phủ ít nhất 6–7 ngày gần nhất (`past_days` ≥ 7).
- [x] Gọi một lần cả năm cho một tỉnh: thời gian phản hồi và kích thước JSON?
  → Năm 2025, `era5`, 5 biến: **0,59 s, 342 KB, 8.760 dòng**. *(notebook mục 7d)* Theo cách đếm quota thì 1 năm ≈ **26 lượt** (26 khối 2 tuần; 5 biến không làm giảm số lượt vì chỉ *quá* 10 biến mới tính thêm). Cách tính này khớp với ước tính backfill ở mục Quota.
- [x] So 1 ngày cũ: Forecast `past_days` và Archive lệch nhau bao nhiêu (nhiệt độ, lượng mưa)?
  → Ngày 2026-12-08, Forecast `past_days=10` so với Archive **mặc định**: **trùng khớp hoàn toàn** (24/24 giờ, lệch 0 ở cả 5 biến). *(notebook mục 7e)*
  Lưu ý: so với Archive `era5` thì sẽ lệch cỡ mức ở mục 7c (~1 °C nhiệt độ). **Hệ quả:** nếu backfill bằng `era5` rồi nối Forecast cho các ngày gần nhất, chuỗi sẽ có **chỗ gãy** ở điểm nối → cột `source` là bắt buộc. Khi ERA5 có dữ liệu cho những ngày đó thì ghi đè để chuỗi lịch sử đồng nhất.

## Kết luận cho thiết kế bronze/silver
Các quyết định đã chốt trong `decisions.md`; tóm tắt lý do lấy từ kết quả khám phá ở trên:

- **Lưu UTC, hiển thị giờ Việt Nam** (D1): mọi request dùng `timezone=GMT`, `utc_offset_seconds` khác 0 thì từ chối.
- **Bronze giữ nguyên phản hồi mỗi lần gọi**, phân vùng theo ngày lấy (D2). Gọi mỗi giờ trong cùng một lần cập nhật mô hình nhận lại dữ liệu y hệt, nên phần lớn file bronze trùng nội dung. Vẫn ghi đủ vì dung lượng nhỏ (~68 file/giờ) và giữ được dấu vết từng lần lấy; chưa cần cơ chế "chỉ ghi khi khác".
- **Silver phân vùng theo ngày quan trắc (UTC), khoá `(location_id, observed_at)`** (D2, D3). Một giờ được lấy nhiều lần và **giá trị có thể bị sửa** ở lần cập nhật mô hình sau, kể cả các giờ vừa qua → mỗi cột lấy giá trị khác null của lần lấy mới nhất (D12).
- **Không ghi đè bằng null** (D12): cuối chuỗi dự báo có ~11 giờ null.
- **Cửa sổ lấy dữ liệu** (D11): không khí `past_days=1` để nhận bản sửa của các giờ vừa qua; thời tiết `past_days=7` để phủ khoảng trễ 6 ngày của ERA5.
- **Hai nguồn thời tiết, ưu tiên ERA5** (D10, D12): Forecast/Archive mặc định là IFS và lệch ERA5 ~1 °C, nên chuỗi lịch sử dùng ERA5, các ngày gần nhất dùng Forecast; cột `source` ghi rõ nguồn.
- **Không khí bắt đầu từ 2022-08-04** (D14); giờ toàn null bị bỏ.
- **Làm sạch** (D13): chưa thấy giá trị âm, nhưng vẫn đổi giá trị ngoài khoảng hợp lệ thành null để phòng thay đổi phía API.
- **Lưu ý khi diễn giải:** CAMS Global ~45 km là ước tính theo vùng, không phải số đo trạm; ghi rõ trên dashboard và tin nhắn bot.
