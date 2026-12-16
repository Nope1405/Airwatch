from datetime import UTC, datetime, timedelta

import pytest

from app.alerts.logic import Reason, decide, format_alert, in_quiet_hours

# 03:00 UTC = 10:00 giờ Việt Nam
NOW = datetime(2026, 12, 16, 3, 0, tzinfo=UTC)
OBS = NOW - timedelta(minutes=50)


def _decide(**overrides):
    args = dict(threshold=100, quiet_start_hour=22, quiet_end_hour=6, latest_aqi=150.0,
                latest_observed_at=OBS, last_alert_observed_at=None, aqi_since_last_alert=[],
                now=NOW)
    return decide(**{**args, **overrides}).reason


def test_sends_first_alert_when_above_threshold():
    assert _decide() is Reason.SEND


@pytest.mark.parametrize("aqi", [99.0, 100.0])
def test_no_alert_at_or_below_threshold(aqi):
    assert _decide(latest_aqi=aqi) is Reason.BELOW_THRESHOLD


def test_no_alert_without_data_or_with_stale_data():
    assert _decide(latest_aqi=None) is Reason.NO_DATA
    assert _decide(latest_observed_at=NOW - timedelta(hours=3, minutes=1)) is Reason.STALE
    assert _decide(latest_observed_at=NOW - timedelta(hours=3)) is Reason.SEND


def test_no_repeat_while_aqi_stays_above():
    prev = OBS - timedelta(hours=3)
    assert _decide(last_alert_observed_at=prev,
                   aqi_since_last_alert=[140, 160, 150]) is Reason.ALREADY_ALERTED


def test_repeat_after_dropping_below_then_rising_again():
    prev = OBS - timedelta(hours=3)
    assert _decide(last_alert_observed_at=prev,
                   aqi_since_last_alert=[120, 100, 150]) is Reason.SEND


def test_same_hour_never_alerted_twice():
    assert _decide(last_alert_observed_at=OBS, aqi_since_last_alert=[90]) is Reason.ALREADY_ALERTED


def test_quiet_hours_defer_alert():
    night = datetime(2026, 12, 16, 16, 30, tzinfo=UTC)  # 23:30 giờ VN
    assert _decide(now=night, latest_observed_at=night - timedelta(minutes=30)) \
        is Reason.QUIET_HOURS


@pytest.mark.parametrize(("vn_hour", "start", "end", "expected"), [
    (23, 22, 6, True), (2, 22, 6, True), (6, 22, 6, False), (21, 22, 6, False),
    (13, 12, 14, True), (14, 12, 14, False), (3, 0, 0, False),
])
def test_in_quiet_hours(vn_hour, start, end, expected):
    now = datetime(2026, 12, 16, vn_hour, 15, tzinfo=UTC) - timedelta(hours=7)
    assert in_quiet_hours(now, start, end) is expected


def test_format_alert_uses_vietnam_time_and_attribution():
    text = format_alert(province_name="Thành phố Hà Nội", aqi=153.4, category_name="Xấu",
                        pm2_5=61.2, observed_at=OBS, advice="Hạn chế ra ngoài.", threshold=100)
    assert "AQI <b>153</b> (Xấu)" in text
    assert "09:10 16/12" in text  # 02:10 UTC
    assert "Open-Meteo" in text
