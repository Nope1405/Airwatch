"""Job cảnh báo: chạy sau dbt build mỗi giờ (pipelines/run.py) hoặc chạy tay.

    python -m app.alerts.job            # gửi thật
    python -m app.alerts.job --dry-run  # chỉ in ra sẽ gửi cho ai
"""

from __future__ import annotations

import argparse
import logging
from collections import Counter, defaultdict
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.alerts.logic import Reason, decide, format_alert
from app.db import app_session
from app.dwh import Dwh
from app.models import AlertSent, Subscription, User
from app.telegram_api import ChatUnavailable, TelegramSender

log = logging.getLogger("airwatch.alerts")


class Sender(Protocol):
    def send(self, chat_id: int, text: str) -> None: ...


def run_alerts(
    session: Session,
    dwh: Dwh,
    sender: Sender | None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Xét mọi đăng ký đang bật. sender=None: chạy thử, không gửi, không ghi alerts_sent."""
    now = now or datetime.now(UTC)
    subs = session.execute(
        select(Subscription, User.telegram_chat_id)
        .join(User)
        .where(Subscription.is_active.is_(True))
    ).all()
    if not subs:
        log.info("Cảnh báo: chưa có đăng ký nào đang bật")
        return {"subscriptions": 0}

    latest = {r["location_id"]: r for r in dwh.latest()}
    last_alert = dict(session.execute(
        select(AlertSent.subscription_id, func.max(AlertSent.observed_at))
        .where(AlertSent.subscription_id.in_([s.id for s, _ in subs]))
        .group_by(AlertSent.subscription_id)
    ).all())

    # Lịch sử AQI từ lần cảnh báo sớm nhất còn cần xét, để biết đã xuống dưới ngưỡng chưa
    history: dict[str, list[tuple[datetime, float]]] = defaultdict(list)
    if last_alert:
        since = min(last_alert.values())
        locs = sorted({s.location_id for s, _ in subs if s.id in last_alert})
        for r in dwh.recent_aqi(locs, since):
            history[r["location_id"]].append((r["observed_at"], r["us_aqi"]))

    reasons: Counter[str] = Counter()
    for sub, chat_id in subs:
        row = latest.get(sub.location_id)
        prev = last_alert.get(sub.id)
        decision = decide(
            threshold=sub.aqi_threshold,
            quiet_start_hour=sub.quiet_start_hour,
            quiet_end_hour=sub.quiet_end_hour,
            latest_aqi=row["us_aqi"] if row else None,
            latest_observed_at=row["observed_at"] if row else None,
            last_alert_observed_at=prev,
            aqi_since_last_alert=[a for t, a in history[sub.location_id] if prev and t > prev],
            now=now,
        )
        reasons[decision.reason] += 1
        if not decision.send:
            continue

        text = format_alert(
            province_name=row["province_name"], aqi=row["us_aqi"],
            category_name=row["category_name"], pm2_5=row["pm2_5"],
            observed_at=row["observed_at"], advice=row["advice"],
            threshold=sub.aqi_threshold,
        )
        if sender is None:
            log.info("[dry-run] gửi chat %s: %s AQI %.0f", chat_id, sub.location_id,
                     row["us_aqi"])
            continue
        try:
            sender.send(chat_id, text)
        except ChatUnavailable:
            log.warning("Chat %s không nhận được tin (chặn bot?), tắt đăng ký %s", chat_id, sub.id)
            sub.is_active = False
            session.commit()
            reasons["chat_unavailable"] += 1
            continue
        except Exception:  # noqa: BLE001 - một tin lỗi không được chặn các tin khác
            log.exception("Gửi cảnh báo đăng ký %s lỗi", sub.id)
            reasons["send_error"] += 1
            continue
        session.add(AlertSent(subscription_id=sub.id, observed_at=row["observed_at"],
                              aqi_value=row["us_aqi"]))
        session.commit()
        reasons["sent"] += 1

    stats = {"subscriptions": len(subs), **{str(k): v for k, v in reasons.items()}}
    if reasons[Reason.STALE]:
        log.warning("Dữ liệu cũ hơn 3 giờ: không gửi cảnh báo cho %d đăng ký",
                    reasons[Reason.STALE])
    log.info("Cảnh báo: %s", stats)
    return stats


def step_alerts(dry_run: bool = False) -> dict[str, Any]:
    """Bước cảnh báo của pipeline. Chưa có token bot thì tự chạy thử (không gửi)."""
    sender = None
    if not dry_run:
        try:
            sender = TelegramSender()
        except Exception as exc:  # noqa: BLE001
            log.warning("Không gửi cảnh báo: %s", exc)
    with app_session() as session:
        return run_alerts(session, Dwh(), sender)


def main() -> None:
    parser = argparse.ArgumentParser(description="Gửi cảnh báo AQI qua Telegram")
    parser.add_argument("--dry-run", action="store_true", help="không gửi, chỉ log")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # URL chứa token bot
    step_alerts(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
