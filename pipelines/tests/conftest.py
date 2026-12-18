"""Fixture dùng chung. Không test nào gọi API thật: httpx.MockTransport giả lập Open-Meteo."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from pipelines import backfill, extract
from pipelines.config import get_settings

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def lake(tmp_path, monkeypatch):
    """Data lake tạm; bỏ giới hạn tốc độ để test chạy nhanh."""
    monkeypatch.setenv("LAKE_PATH", (tmp_path / "lake").as_posix())
    monkeypatch.setenv("REQUESTS_PER_SECOND", "1000")
    get_settings.cache_clear()
    yield tmp_path / "lake"
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def s3_server():
    """S3 giả lập bằng moto (chạy trong tiến trình test), thay cho MinIO."""
    moto_server = pytest.importorskip("moto.server")
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = moto_server.ThreadedMotoServer(ip_address="127.0.0.1", port=port)
    server.start()
    yield f"http://127.0.0.1:{port}"
    server.stop()


@pytest.fixture
def s3_lake(s3_server, monkeypatch):
    monkeypatch.setenv("LAKE_PATH", "s3://lake")
    monkeypatch.setenv("S3_ENDPOINT_URL", s3_server)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setenv("REQUESTS_PER_SECOND", "1000")
    get_settings.cache_clear()
    import boto3

    s3 = boto3.resource("s3", endpoint_url=s3_server, region_name="us-east-1",
                        aws_access_key_id="test", aws_secret_access_key="test")
    bucket = s3.Bucket("lake")
    if bucket.creation_date:
        bucket.objects.all().delete()
    else:
        bucket.create()  # MinIO: service minio-init tạo bucket này
    yield "s3://lake"
    get_settings.cache_clear()


@pytest.fixture
def sleeps(monkeypatch):
    """Ghi lại các lần sleep thay vì chờ thật."""
    calls: list[float] = []
    monkeypatch.setattr(extract, "_sleep", calls.append)
    monkeypatch.setattr(backfill, "_sleep", calls.append)
    return calls


@pytest.fixture
def locations():
    return extract.load_locations()


def load_fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def fake_payload(lat: float, lon: float, variables: list[str], start: date, end: date) -> dict:
    """Phản hồi giống Open-Meteo cho một toạ độ: ô lưới làm tròn 0,1°, giá trị tăng dần theo giờ."""
    hours = ((end - start).days + 1) * 24
    t0 = datetime(start.year, start.month, start.day)
    hourly: dict[str, list] = {
        "time": [(t0 + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(hours)]
    }
    for i, var in enumerate(variables):
        hourly[var] = [round((10 + i + h * 0.1) % 90, 1) for h in range(hours)]
    return {
        "latitude": round(lat, 1),
        "longitude": round(lon, 1),
        "generationtime_ms": 0.1,
        "utc_offset_seconds": 0,
        "timezone": "GMT",
        "timezone_abbreviation": "GMT",
        "elevation": 10.0,
        "hourly_units": {"time": "iso8601", **{v: "unit" for v in variables}},
        "hourly": hourly,
    }


def fake_open_meteo(requests: list[httpx.Request] | None = None):
    """Handler cho httpx.MockTransport: trả dữ liệu theo đúng tham số request."""

    def handler(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(request)
        q = request.url.params
        lats = [float(x) for x in q["latitude"].split(",")]
        lons = [float(x) for x in q["longitude"].split(",")]
        variables = q["hourly"].split(",")
        if "start_date" in q:
            start, end = date.fromisoformat(q["start_date"]), date.fromisoformat(q["end_date"])
        else:
            today = datetime.now(UTC).date()
            start = today - timedelta(days=int(q.get("past_days", 0)))
            end = today + timedelta(days=int(q.get("forecast_days", 5)) - 1)
        payloads = [
            fake_payload(a, b, variables, start, end) for a, b in zip(lats, lons, strict=True)
        ]
        return httpx.Response(200, json=payloads if len(payloads) > 1 else payloads[0])

    return handler


@pytest.fixture
def sent_requests() -> list[httpx.Request]:
    return []


@pytest.fixture
def mock_client(sent_requests):
    """Client giả lập Open-Meteo; các request đã gửi nằm trong fixture `sent_requests`."""
    client = httpx.Client(transport=httpx.MockTransport(fake_open_meteo(sent_requests)))
    yield client
    client.close()
