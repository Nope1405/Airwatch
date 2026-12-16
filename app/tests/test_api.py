"""API với database test thật: bảng app (Alembic) + schema marts thu nhỏ (conftest)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.main import app, get_dwh
from app.db import get_app_session
from app.dwh import Dwh

pytestmark = pytest.mark.integration


@pytest.fixture
def client(app_db, marts):
    def session_override():
        with Session(app_db, expire_on_commit=False) as s:
            yield s

    app.dependency_overrides[get_app_session] = session_override
    app.dependency_overrides[get_dwh] = lambda: Dwh(marts)
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_locations_and_latest(client):
    assert [r["location_id"] for r in client.get("/locations").json()] == ["ha_noi", "ho_chi_minh"]
    latest = client.get("/aqi/latest").json()
    assert [r["location_id"] for r in latest] == ["ha_noi", "ho_chi_minh"]  # AQI cao trước
    one = client.get("/aqi/latest", params={"location_id": "ha_noi"}).json()
    assert len(one) == 1 and one[0]["category_name"] == "Xấu"
    assert one[0]["observed_at"].endswith("Z")
    assert client.get("/aqi/latest", params={"location_id": "xyz"}).status_code == 404


def test_history_forecast_rankings(client):
    history = client.get("/aqi/history", params={"location_id": "ha_noi"}).json()
    assert 24 <= len(history) <= 48
    bad = client.get("/aqi/history",
                     params={"location_id": "ha_noi", "from": "2026-12-10", "to": "2026-12-01"})
    assert bad.status_code == 422
    forecast = client.get("/aqi/forecast", params={"location_id": "ha_noi", "hours": 6})
    assert len(forecast.json()) == 6
    ranking = client.get("/rankings", params={"days": 7}).json()
    assert [(r["rank"], r["location_id"]) for r in ranking] == [(1, "ha_noi"), (2, "ho_chi_minh")]
    assert ranking[0]["hours_over_100"] == 35


def test_subscription_create_update_delete(client):
    body = {"telegram_chat_id": 999, "location_id": "ha_noi", "aqi_threshold": 80}
    created = client.post("/subscriptions", json=body)
    assert created.status_code == 201
    sub = created.json()
    assert sub["aqi_threshold"] == 80 and sub["is_active"] and sub["quiet_start_hour"] == 22

    again = client.post("/subscriptions", json={**body, "aqi_threshold": 120}).json()
    assert again["id"] == sub["id"] and again["aqi_threshold"] == 120  # cập nhật, không trùng

    assert client.post("/subscriptions", json={**body, "location_id": "xyz"}).status_code == 404
    assert client.post("/subscriptions", json={**body, "aqi_threshold": 900}).status_code == 422
    assert client.delete(f"/subscriptions/{sub['id']}").status_code == 204
    assert client.delete(f"/subscriptions/{sub['id']}").status_code == 404
