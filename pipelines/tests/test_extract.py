from datetime import UTC, datetime

import httpx
import pytest

from pipelines import extract, storage

from .conftest import load_fixture


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fetch_json_retries_server_error_then_succeeds(lake, sleeps):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(500) if len(calls) == 1 else httpx.Response(200, json={"ok": 1})

    assert extract.fetch_json(_client(handler), "https://x.test/api", {}) == {"ok": 1}
    assert len(calls) == 2
    assert any(s >= 1 for s in sleeps), "phải chờ (backoff) trước khi thử lại"


def test_fetch_json_retries_network_error(lake, sleeps):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) < 3:
            raise httpx.ConnectError("WinError 10054", request=request)
        return httpx.Response(200, json=[1])

    assert extract.fetch_json(_client(handler), "https://x.test/api", {}) == [1]
    assert len(calls) == 3


def test_fetch_json_does_not_retry_bad_request(lake, sleeps):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(400, json={"error": True, "reason": "Cannot initialize"})

    with pytest.raises(httpx.HTTPStatusError):
        extract.fetch_json(_client(handler), "https://x.test/api", {})
    assert len(calls) == 1


def test_fetch_json_gives_up_after_max_retries(lake, sleeps, monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429)

    with pytest.raises(httpx.HTTPStatusError):
        extract.fetch_json(_client(handler), "https://x.test/api", {})
    assert len(calls) == 5  # HTTP_MAX_RETRIES mặc định


def test_estimate_api_calls():
    assert extract.estimate_api_calls(34, 6, 7) == 34
    assert extract.estimate_api_calls(1, 28, 5) == 2
    assert extract.estimate_api_calls(1, 14, 15) == 1.5


def test_extract_writes_one_bronze_file_per_location(lake, sleeps, locations):
    hn_hcm = [loc for loc in locations if loc.location_id in ("ha_noi", "ho_chi_minh")]
    sent = []

    def handler(request):
        sent.append(request)
        return httpx.Response(200, json=load_fixture("air_quality_2_locations.json"))

    fetched_at = datetime(2026, 12, 16, 7, 0, tzinfo=UTC)
    paths = extract.extract(extract.AIR_QUALITY, hn_hcm, fetched_at,
                            extra_params={"past_days": 1}, client=_client(handler))

    assert len(sent) == 1, "34 tỉnh (ở đây 2) phải đi chung một request"
    q = sent[0].url.params
    assert q["timezone"] == "GMT" and q["domains"] == "cams_global" and q["past_days"] == "1"
    assert q["latitude"] == "21.0285,10.7769"

    assert [p.rsplit("/", 1)[-1] for p in paths] == [
        "ha_noi_20261216T070000Z.json",
        "ho_chi_minh_20261216T070000Z.json",
    ]
    doc = storage.read_json(paths[1])
    assert doc["metadata"]["location_id"] == "ho_chi_minh"
    assert doc["metadata"]["endpoint"] == "air_quality"
    assert doc["metadata"]["params"]["latitude"] == 10.7769
    assert doc["response"]["latitude"] == 10.800003  # nguyên trạng, không sửa


def test_extract_rejects_swapped_order(lake, sleeps, locations):
    by_id = {loc.location_id: loc for loc in locations}
    hcm_hn = [by_id["ho_chi_minh"], by_id["ha_noi"]]
    handler = lambda request: httpx.Response(  # noqa: E731
        200, json=load_fixture("air_quality_2_locations.json")  # thứ tự HN, HCM
    )
    with pytest.raises(ValueError, match="sai thứ tự"):
        extract.extract(extract.AIR_QUALITY, hcm_hn, datetime.now(UTC), client=_client(handler))
    assert storage.list_files(storage.lake_root()) == [], "lỗi thì không ghi bronze"


def test_extract_rejects_wrong_number_of_results(lake, sleeps, locations):
    handler = lambda request: httpx.Response(  # noqa: E731
        200, json=load_fixture("air_quality_2_locations.json")
    )
    with pytest.raises(ValueError, match="Gửi 3 toạ độ"):
        extract.extract(extract.AIR_QUALITY, locations[:3], datetime.now(UTC),
                        client=_client(handler))


def test_extract_hourly_calls_both_endpoints(lake, sleeps, locations, mock_client, sent_requests):
    paths = extract.extract_hourly(locations, datetime.now(UTC), client=mock_client)
    assert len(sent_requests) == 2
    assert {r.url.host for r in sent_requests} == {
        "air-quality-api.open-meteo.com",
        "api.open-meteo.com",
    }
    weather = next(r for r in sent_requests if r.url.host == "api.open-meteo.com")
    assert weather.url.params["models"] == "ecmwf_ifs"
    assert weather.url.params["past_days"] == "7"
    assert len(paths) == 2 * len(locations)
