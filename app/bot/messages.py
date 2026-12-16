"""Soạn nội dung tin nhắn của bot (thuần, để test). Telegram parse_mode HTML."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from html import escape
from typing import Any

from app.alerts.logic import VN_TZ

ATTRIBUTION = "<i>Dữ liệu: Open-Meteo.com (mô hình CAMS, ước tính theo vùng ~45 km)</i>"
WEEKDAYS = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]

HELP = (
    "🌫️ <b>AirWatch VN</b> – cảnh báo chất lượng không khí 34 tỉnh thành.\n\n"
    "/subscribe – chọn tỉnh muốn theo dõi\n"
    "/now – chỉ số hiện tại các tỉnh bạn theo dõi\n"
    "/forecast – dự báo các ngày tới\n"
    "/threshold 100 – cảnh báo khi AQI vượt mức này (mặc định 100)\n"
    "/quiet 22 6 – không nhắn từ 22h đến 6h (/quiet off để tắt)\n"
    "/list – các tỉnh đang theo dõi\n"
    "/unsubscribe – bỏ theo dõi\n\n"
    "Thang US AQI: 0–50 Tốt · 51–100 Trung bình · 101–150 Kém với nhóm nhạy cảm · "
    "151–200 Xấu · 201–300 Rất xấu · trên 300 Nguy hại.\n\n" + ATTRIBUTION
)

CATEGORY_ICON = {
    "Tốt": "🟢", "Trung bình": "🟡", "Kém với nhóm nhạy cảm": "🟠",
    "Xấu": "🔴", "Rất xấu": "🟣", "Nguy hại": "🟤",
}


def _icon(category: str | None) -> str:
    return CATEGORY_ICON.get(category or "", "⚪")


def _local(ts: datetime) -> datetime:
    return ts.astimezone(VN_TZ)


def format_now(rows: list[dict[str, Any]], title: str | None = None) -> str:
    if not rows:
        return "Chưa có số liệu. Thử lại sau ít phút."
    lines = [f"<b>{escape(title)}</b>"] if title else []
    for r in rows:
        pm = f" · PM2.5 {r['pm2_5']:.0f}" if r.get("pm2_5") is not None else ""
        lines.append(f"{_icon(r['category_name'])} <b>{escape(r['province_name'])}</b>: "
                     f"AQI {r['us_aqi']:.0f} ({r['category_name']}){pm}")
    newest = max(r["observed_at"] for r in rows)
    lines.append(f"\nCập nhật {_local(newest):%H:%M %d/%m}.")
    if len(rows) == 1:
        lines.append(escape(rows[0]["advice"]))
    lines.append(ATTRIBUTION)
    return "\n".join(lines)


def format_forecast(province_name: str, rows: list[dict[str, Any]]) -> str:
    """Theo từng ngày (giờ VN): AQI cao nhất và lúc mấy giờ."""
    if not rows:
        return f"<b>{escape(province_name)}</b>: chưa có dự báo."
    by_day: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        if r["us_aqi"] is not None:
            by_day[_local(r["observed_at"]).date()].append(r)
    lines = [f"<b>{escape(province_name)}</b> – dự báo AQI cao nhất mỗi ngày:"]
    for day, items in sorted(by_day.items()):
        peak = max(items, key=lambda r: r["us_aqi"])
        lines.append(
            f"{_icon(peak['category_name'])} {WEEKDAYS[day.weekday()]} {day:%d/%m}: "
            f"{peak['us_aqi']:.0f} lúc {_local(peak['observed_at']):%H}h ({peak['category_name']})"
        )
    return "\n".join(lines)


def format_subscriptions(subs: list[tuple[str, int, int, int]]) -> str:
    """subs: (tên tỉnh, ngưỡng, giờ yên tĩnh bắt đầu, kết thúc)."""
    if not subs:
        return "Bạn chưa theo dõi tỉnh nào. Gõ /subscribe để chọn."
    lines = ["<b>Đang theo dõi:</b>"]
    for name, threshold, q_start, q_end in subs:
        quiet = "không có giờ yên tĩnh" if q_start == q_end else f"yên tĩnh {q_start}h–{q_end}h"
        lines.append(f"• {escape(name)}: cảnh báo khi AQI > {threshold}, {quiet}")
    return "\n".join(lines)


def parse_threshold(args: list[str]) -> int | None:
    if len(args) != 1 or not args[0].isdigit():
        return None
    value = int(args[0])
    return value if 0 <= value <= 500 else None


def parse_quiet(args: list[str]) -> tuple[int, int] | None:
    """'/quiet 22 6' -> (22, 6); '/quiet off' -> (0, 0) (tắt)."""
    if len(args) == 1 and args[0].lower() in {"off", "tat", "tắt"}:
        return (0, 0)
    if len(args) != 2 or not all(a.isdigit() for a in args):
        return None
    start, end = int(args[0]), int(args[1])
    if not (0 <= start <= 23 and 0 <= end <= 23):
        return None
    return (start, end)
