"""Kết nối database: airwatch_app (OLTP, đọc-ghi) và airwatch_dwh (chỉ đọc marts)."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from pipelines.config import get_settings

# Phiên làm việc luôn ở UTC (decisions.md D1): kết quả giống nhau dù server đặt múi giờ nào
UTC_SESSION = {"options": "-c timezone=UTC"}


def make_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True, connect_args=UTC_SESSION)


@lru_cache
def app_engine() -> Engine:
    return make_engine(get_settings().app_db_url)


@lru_cache
def dwh_engine() -> Engine:
    return make_engine(get_settings().dwh_url)


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(app_engine(), expire_on_commit=False)


def app_session() -> Session:
    return _session_factory()()


def get_app_session() -> Iterator[Session]:
    """Dependency cho FastAPI: một session mỗi request."""
    with app_session() as session:
        yield session
