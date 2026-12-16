# Dashboard

Streamlit, chỉ đọc schema `marts` của `airwatch_dwh` (cấu hình trong `.env`).

```powershell
.\.venv\Scripts\streamlit run dashboard\app.py
```

Gồm: bản đồ AQI hiện tại 34 tỉnh, xếp hạng 7 ngày, 48 giờ qua và dự báo, xu hướng theo tháng,
AQI theo giờ trong ngày, ảnh hưởng của mưa và gió. Dữ liệu cache 10 phút; pipeline cập nhật mỗi giờ.
