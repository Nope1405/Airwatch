"""Job cảnh báo với airwatch_test thật (bảng app), kho dữ liệu giả lập trong bộ nhớ."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app import repository
from app.alerts.job import run_alerts
from app.models import AlertSent, Subscription
from app.telegram_api import ChatUnavailable

pytestmark = pytest.mark.integration

NOON_VN = datetime(2026, 12, 16, 5, 0, tzinfo=UTC)  # 12:00 giờ Việt Nam


class FakeDwh:
    def __init__(self):
        self.aqi: dict[str, list[tuple[datetime, float]]] = {"ha_noi": [], "hue": []}

    def add(self, loc, when, aqi):
        self.aqi[loc].append((when, aqi))

    def latest(self):
        return [{"location_id": loc, "province_name": loc, "observed_at": t, "us_aqi": a,
                 "pm2_5": 50.0, "category_name": "Xấu", "advice": "Hạn chế ra ngoài."}
                for loc, rows in self.aqi.items() if rows for t, a in [max(rows)]]

    def recent_aqi(self, locs, since):
        return [{"location_id": loc, "observed_at": t, "us_aqi": a}
                for loc in locs for t, a in sorted(self.aqi[loc]) if t >= since]


class FakeSender:
    def __init__(self, unavailable=()):
        self.sent: list[tuple[int, str]] = []
        self.unavailable = set(unavailable)

    def send(self, chat_id, text):
        if chat_id in self.unavailable:
            raise ChatUnavailable(str(chat_id))
        self.sent.append((chat_id, text))


def _alerts(session):
    return session.scalar(select(func.count()).select_from(AlertSent))


def test_alert_lifecycle(session):
    repository.subscribe(session, 111, "ha_noi", 100)
    dwh, sender = FakeDwh(), FakeSender()

    def hour(h, aqi):
        t = NOON_VN + timedelta(hours=h)
        dwh.add("ha_noi", t, aqi)
        return run_alerts(session, dwh, sender, now=t + timedelta(minutes=10))

    assert hour(0, 90).get("sent", 0) == 0          # dưới ngưỡng
    assert hour(1, 130)["sent"] == 1                # vượt: gửi
    assert hour(2, 140).get("sent", 0) == 0         # vẫn cao: không gửi lặp
    assert hour(3, 95).get("sent", 0) == 0          # xuống dưới ngưỡng
    assert hour(4, 120)["sent"] == 1                # vượt lại: gửi
    assert _alerts(session) == 2
    assert all(chat == 111 for chat, _ in sender.sent)
    assert "AQI <b>130</b>" in sender.sent[0][1]


def test_quiet_hours_defer_then_send(session):
    repository.subscribe(session, 222, "ha_noi", 100)
    dwh, sender = FakeDwh(), FakeSender()
    night = datetime(2026, 12, 16, 22, 0, tzinfo=UTC)  # 05:00 sáng 17/12 giờ VN
    dwh.add("ha_noi", night, 150)
    stats = run_alerts(session, dwh, sender, now=night + timedelta(minutes=10))
    assert stats["quiet_hours"] == 1 and not sender.sent

    morning = night + timedelta(hours=1)  # 06:00 giờ VN: hết giờ yên tĩnh
    dwh.add("ha_noi", morning, 150)
    assert run_alerts(session, dwh, sender, now=morning + timedelta(minutes=10))["sent"] == 1


def test_dry_run_and_stale_data_send_nothing(session):
    repository.subscribe(session, 333, "ha_noi", 100)
    dwh = FakeDwh()
    dwh.add("ha_noi", NOON_VN, 200)
    assert run_alerts(session, dwh, None, now=NOON_VN + timedelta(minutes=5)).get("sent", 0) == 0
    assert run_alerts(session, dwh, FakeSender(), now=NOON_VN + timedelta(hours=4))["stale"] == 1
    assert _alerts(session) == 0


def test_blocked_chat_deactivates_subscription(session):
    sub = repository.subscribe(session, 444, "ha_noi", 100)
    repository.subscribe(session, 555, "ha_noi", 100)
    dwh = FakeDwh()
    dwh.add("ha_noi", NOON_VN, 200)
    stats = run_alerts(session, dwh, FakeSender(unavailable={444}),
                       now=NOON_VN + timedelta(minutes=5))
    assert stats["sent"] == 1 and stats["chat_unavailable"] == 1
    assert session.get(Subscription, sub.id).is_active is False
