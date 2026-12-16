"""Bảng users, subscriptions, alerts_sent (mục 4.2)

Revision ID: 0001
Revises:
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("telegram_chat_id", sa.BigInteger, nullable=False, unique=True),
        sa.Column("display_name", sa.String(200)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )
    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("location_id", sa.String(64), nullable=False),
        sa.Column("aqi_threshold", sa.SmallInteger, nullable=False, server_default="100"),
        sa.Column("quiet_start_hour", sa.SmallInteger, nullable=False, server_default="22"),
        sa.Column("quiet_end_hour", sa.SmallInteger, nullable=False, server_default="6"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "location_id"),
        sa.CheckConstraint("aqi_threshold between 0 and 500", name="ck_threshold_range"),
        sa.CheckConstraint(
            "quiet_start_hour between 0 and 23 and quiet_end_hour between 0 and 23",
            name="ck_quiet_hours",
        ),
    )
    op.create_table(
        "alerts_sent",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("subscription_id", sa.Integer,
                  sa.ForeignKey("subscriptions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("aqi_value", sa.Float, nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.UniqueConstraint("subscription_id", "observed_at"),
    )
    op.create_index("ix_alerts_sent_subscription_observed", "alerts_sent",
                    ["subscription_id", "observed_at"])


def downgrade() -> None:
    op.drop_table("alerts_sent")
    op.drop_table("subscriptions")
    op.drop_table("users")
