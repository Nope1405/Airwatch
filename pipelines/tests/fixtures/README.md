Dữ liệu mẫu cho unit test. Test **không bao giờ gọi API thật**.

- `air_quality_2_locations.json`: phản hồi Air Quality cho 2 toạ độ (Hà Nội, TP.HCM), dạng danh sách
  như khi gọi nhiều toạ độ trong một request. Cấu trúc theo phản hồi thật (data_exploration.md), giá trị
  được chọn để kiểm tra các trường hợp: giờ cuối toàn null, giá trị âm (`ozone` -1.0), `us_aqi` kiểu số
  nguyên, dữ liệu vắt qua nửa đêm UTC (2 partition ngày).
- Các test khác dùng `fake_open_meteo` trong `conftest.py` để sinh phản hồi theo tham số request.
