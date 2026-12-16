"""Bảng của airwatch_app (mục 4.2). Thay đổi bảng: sửa ở đây rồi tạo migration Alembic."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

DEFAULT_THRESHOLD = 100
DEFAULT_QUIET_START = 22  # giờ Việt Nam
DEFAULT_QUIET_END = 6


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_chat_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    display_name: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now())

    subscriptions: Mapped[list[Subscription]] = relationship(back_populates="user")


class Subscription(Base):
    """Một người theo dõi một tỉnh. Huỷ = is_active false (giữ lịch sử cho phân tích/CDC)."""

    __tablename__ = "subscriptions"
    __table_args__ = (
        UniqueConstraint("user_id", "location_id"),
        CheckConstraint("aqi_threshold between 0 and 500", name="ck_threshold_range"),
        CheckConstraint("quiet_start_hour between 0 and 23 and quiet_end_hour between 0 and 23",
                        name="ck_quiet_hours"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    location_id: Mapped[str] = mapped_column(String(64))
    aqi_threshold: Mapped[int] = mapped_column(SmallInteger, default=DEFAULT_THRESHOLD,
                                               server_default=str(DEFAULT_THRESHOLD))
    # Giờ yên tĩnh [start, end) theo giờ Việt Nam; start == end nghĩa là không có giờ yên tĩnh
    quiet_start_hour: Mapped[int] = mapped_column(SmallInteger, default=DEFAULT_QUIET_START,
                                                  server_default=str(DEFAULT_QUIET_START))
    quiet_end_hour: Mapped[int] = mapped_column(SmallInteger, default=DEFAULT_QUIET_END,
                                                server_default=str(DEFAULT_QUIET_END))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now(), onupdate=func.now())

    user: Mapped[User] = relationship(back_populates="subscriptions")


class AlertSent(Base):
    __tablename__ = "alerts_sent"
    __table_args__ = (
        UniqueConstraint("subscription_id", "observed_at"),
        Index("ix_alerts_sent_subscription_observed", "subscription_id", "observed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    subscription_id: Mapped[int] = mapped_column(
        ForeignKey("subscriptions.id", ondelete="CASCADE"))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    aqi_value: Mapped[float] = mapped_column(Float)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
