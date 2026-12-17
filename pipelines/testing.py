"""Tiện ích cho test cần PostgreSQL thật."""

from __future__ import annotations

import os

import pytest


def db_unavailable(reason: str) -> None:
    """Máy dev chưa có database: bỏ qua test. CI đặt REQUIRE_DB=1: báo lỗi, không bỏ qua."""
    if os.environ.get("REQUIRE_DB") == "1":
        pytest.fail(f"REQUIRE_DB=1 nhưng {reason}")
    pytest.skip(reason)
