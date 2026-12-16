from datetime import UTC, datetime, timedelta

import pytest

from app.bot import messages


@pytest.mark.parametrize(("args", "expected"), [
    (["100"], 100), (["0"], 0), (["500"], 500), (["501"], None), (["-5"], None),
    (["abc"], None), ([], None), (["50", "60"], None),
])
def test_parse_threshold(args, expected):
    assert messages.parse_threshold(args) == expected


@pytest.mark.parametrize(("args", "expected"), [
    (["22", "6"], (22, 6)), (["off"], (0, 0)), (["tắt"], (0, 0)), (["24", "6"], None),
    (["22"], None), (["a", "b"], None),
])
def test_parse_quiet(args, expected):
    assert messages.parse_quiet(args) == expected


def test_format_forecast_groups_by_vietnam_day_and_takes_peak():
    start = datetime(2026, 12, 16, 16, 0, tzinfo=UTC)  # 23:00 16/12 giờ VN
    rows = [
        {"observed_at": start, "us_aqi": 80.0, "category_name": "Trung bình"},
        {"observed_at": start + timedelta(hours=1), "us_aqi": 120.0,  # 00:00 17/12
         "category_name": "Kém với nhóm nhạy cảm"},
        {"observed_at": start + timedelta(hours=8), "us_aqi": 90.0, "category_name": "Trung bình"},
    ]
    text = messages.format_forecast("Hà Nội", rows)
    assert "T4 16/12: 80 lúc 23h" in text
    assert "T5 17/12: 120 lúc 00h" in text


def test_format_now_escapes_html_and_shows_advice_for_one_province():
    row = {"province_name": "A<b>", "us_aqi": 42.0, "category_name": "Tốt", "pm2_5": 5.0,
           "observed_at": datetime(2026, 12, 16, 2, tzinfo=UTC), "advice": "Ra ngoài thoải mái."}
    text = messages.format_now([row])
    assert "A&lt;b&gt;" in text and "Ra ngoài thoải mái." in text and "09:00 16/12" in text


def test_format_subscriptions():
    assert "chưa theo dõi" in messages.format_subscriptions([])
    text = messages.format_subscriptions([("Huế", 80, 22, 6), ("Cà Mau", 100, 0, 0)])
    assert "AQI > 80, yên tĩnh 22h–6h" in text and "không có giờ yên tĩnh" in text
