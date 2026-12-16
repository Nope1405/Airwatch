"""Thao tác người dùng và đăng ký trên airwatch_app, dùng chung cho API và bot."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DEFAULT_THRESHOLD, Subscription, User


def get_or_create_user(session: Session, chat_id: int, display_name: str | None = None) -> User:
    user = session.scalar(select(User).where(User.telegram_chat_id == chat_id))
    if user is None:
        user = User(telegram_chat_id=chat_id, display_name=display_name)
        session.add(user)
        session.flush()
    elif display_name and user.display_name != display_name:
        user.display_name = display_name
    return user


def subscribe(
    session: Session,
    chat_id: int,
    location_id: str,
    threshold: int | None = None,
    display_name: str | None = None,
) -> Subscription:
    """Đăng ký (hoặc bật lại) theo dõi một tỉnh. Ngưỡng mặc định lấy theo các đăng ký khác."""
    user = get_or_create_user(session, chat_id, display_name)
    sub = session.scalar(select(Subscription).where(
        Subscription.user_id == user.id, Subscription.location_id == location_id))
    if threshold is None:
        threshold = user_threshold(session, user.id)
    if sub is None:
        sub = Subscription(user_id=user.id, location_id=location_id, aqi_threshold=threshold)
        session.add(sub)
    else:
        sub.is_active = True
        sub.aqi_threshold = threshold
    session.commit()
    return sub


def user_threshold(session: Session, user_id: int) -> int:
    current = session.scalar(
        select(Subscription.aqi_threshold)
        .where(Subscription.user_id == user_id, Subscription.is_active.is_(True))
        .order_by(Subscription.updated_at.desc())
        .limit(1)
    )
    return current if current is not None else DEFAULT_THRESHOLD


def active_subscriptions(session: Session, chat_id: int) -> list[Subscription]:
    return list(session.scalars(
        select(Subscription).join(User)
        .where(User.telegram_chat_id == chat_id, Subscription.is_active.is_(True))
        .order_by(Subscription.location_id)
    ))


def unsubscribe(session: Session, chat_id: int, location_id: str) -> bool:
    for sub in active_subscriptions(session, chat_id):
        if sub.location_id == location_id:
            sub.is_active = False
            session.commit()
            return True
    return False


def deactivate(session: Session, subscription_id: int) -> bool:
    sub = session.get(Subscription, subscription_id)
    if sub is None or not sub.is_active:
        return False
    sub.is_active = False
    session.commit()
    return True


def set_threshold(session: Session, chat_id: int, threshold: int) -> int:
    """Đổi ngưỡng cho mọi tỉnh đang theo dõi. Trả số đăng ký đã đổi."""
    subs = active_subscriptions(session, chat_id)
    for sub in subs:
        sub.aqi_threshold = threshold
    session.commit()
    return len(subs)


def set_quiet_hours(session: Session, chat_id: int, start_hour: int, end_hour: int) -> int:
    subs = active_subscriptions(session, chat_id)
    for sub in subs:
        sub.quiet_start_hour = start_hour
        sub.quiet_end_hour = end_hour
    session.commit()
    return len(subs)
