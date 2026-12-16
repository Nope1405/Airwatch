# Ứng dụng (GĐ 3)

```
api/main.py        FastAPI: /locations, /aqi/latest, /aqi/history, /aqi/forecast, /rankings,
                   POST /subscriptions, DELETE /subscriptions/{id}
bot/main.py        Bot Telegram: /start /subscribe /now /forecast /threshold /quiet /list /unsubscribe
bot/messages.py    Soạn tin nhắn (thuần, có test)
alerts/logic.py    Quyết định có gửi cảnh báo không (thuần, có test) – decisions.md D17
alerts/job.py      Đọc đăng ký + marts, gửi Telegram, ghi alerts_sent
models.py          Bảng airwatch_app; migrations/ do Alembic quản lý
dwh.py             Truy vấn chỉ đọc vào marts của airwatch_dwh
repository.py      Thao tác người dùng/đăng ký dùng chung cho API và bot
```

Cách chạy: xem README gốc, mục "Ứng dụng (GĐ 3)".
