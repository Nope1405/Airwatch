# Dashboard

Streamlit, chỉ đọc schema `marts` của `airwatch_dwh` (cấu hình trong `.env`).

```powershell
.\.venv\Scripts\streamlit run dashboard\app.py
```

Gồm: câu tóm tắt và thang AQI cả nước (mỗi tỉnh một chấm), bản đồ và bảng hiện tại 34 tỉnh,
chi tiết một tỉnh (48 giờ qua và dự báo, theo tháng, theo giờ trong ngày), xếp hạng 7 ngày,
ảnh hưởng của mưa và gió. Dữ liệu cache 10 phút; pipeline cập nhật mỗi giờ.

Giao diện: màu và phông (Be Vietnam Pro) nằm trong `.streamlit/config.toml` ở gốc repo, nên
phải chạy lệnh trên từ gốc repo. Khung giao diện để trung tính; chỉ thang mức AQI mang màu, và
mọi biểu đồ AQI dùng dải 6 mức làm nền.

Bản đồ có hai chế độ: AQI (chấm màu theo mức) và nhiệt độ (ảnh nội suy IDW từ 34 tỉnh, cắt
theo ranh giới quốc gia). Ranh giới lấy từ `dashboard/data/vn_boundary.geojson`, bộ
[geoBoundaries](https://www.geoboundaries.org/) VNM ADM0 bản rút gọn (CC BY 4.0). File này
không có polygon quần đảo Hoàng Sa và Trường Sa nên bản đồ ghi nhãn riêng cho hai quần đảo.
