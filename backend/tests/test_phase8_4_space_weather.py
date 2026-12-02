from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from astroguard_api.space_intelligence import space_weather


def test_table_to_records_converts_noaa_header_rows():
    payload = [
        ["time_tag", "Kp", "a_running"],
        ["2026-11-16 00:00:00", "2.33", "7"],
        ["2026-11-16 03:00:00", "3.00", "9"],
    ]

    records = space_weather._table_to_records(payload)

    assert len(records) == 2
    assert records[0]["Kp"] == "2.33"
    assert records[1]["time_tag"] == "2026-11-16 03:00:00"


def test_table_to_records_ignores_malformed_rows():
    payload = [
        ["time_tag", "Kp"],
        ["2026-11-16", "2"],
        ["bad-row"],
        None,
        ["", ""],
    ]

    records = space_weather._table_to_records(payload)

    assert records == [{"time_tag": "2026-11-16", "Kp": "2"}]


def test_table_to_records_rejects_invalid_payloads():
    assert space_weather._table_to_records(None) == []
    assert space_weather._table_to_records([]) == []
    assert space_weather._table_to_records([["time_tag"]]) == []
    assert space_weather._table_to_records(["bad", ["x"]]) == []


def test_object_feed_supports_live_noaa_kp_shape():
    payload = [
        {"time_tag": "2026-11-24T00:00:00", "Kp": 1.0, "station_count": 8},
        {"time_tag": "2026-11-24T03:00:00", "Kp": 0.33, "station_count": 8},
        "invalid",
    ]

    records = space_weather._normalise_feed(payload)

    assert records == [
        {"time_tag": "2026-11-24T00:00:00", "Kp": 1.0, "station_count": 8},
        {"time_tag": "2026-11-24T03:00:00", "Kp": 0.33, "station_count": 8},
    ]


def test_normalise_alerts_filters_non_dictionary_items():
    payload = [
        {
            "product_id": "ALERT",
            "issue_datetime": "2026-11-16T00:00:00",
            "message": "Test alert",
            "message_type": "ALERT",
            "serial_number": "1",
            "unexpected": "ignored",
        },
        "invalid",
        None,
    ]

    records = space_weather._normalise_alerts(payload)

    assert len(records) == 1
    assert records[0]["product_id"] == "ALERT"
    assert "unexpected" not in records[0]


def test_safe_number_rejects_invalid_and_non_finite_values():
    assert space_weather._safe_number("3.5") == 3.5
    assert space_weather._safe_number(None) is None
    assert space_weather._safe_number("not-a-number") is None
    assert space_weather._safe_number("NaN") is None
    assert space_weather._safe_number("Infinity") is None


def test_bounded_limit_clamps_values():
    assert space_weather._bounded_limit(10) == 10
    assert space_weather._bounded_limit(0) == 1
    assert space_weather._bounded_limit(900) == 500


def test_cache_uses_cached_payload(monkeypatch):
    space_weather.clear_cache()
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return [["time_tag", "Kp"], ["2026-11-16", "2"]]

    monkeypatch.setattr(space_weather, "_fetch_json", fake_fetch)

    first, first_cached = space_weather._cached_fetch("kp")
    second, second_cached = space_weather._cached_fetch("kp")

    assert first == second
    assert first_cached is False
    assert second_cached is True
    assert len(calls) == 1

    space_weather.clear_cache()


def test_cache_rejects_unknown_product():
    try:
        space_weather._cached_fetch("unknown")
    except ValueError as exc:
        assert "Unsupported NOAA product" in str(exc)
    else:
        raise AssertionError("Expected ValueError")


def test_api_routes_are_registered():
    app = FastAPI()
    app.include_router(space_weather.router, prefix="/weather")
    client = TestClient(app)

    response = client.get("/weather/health")

    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "NOAA Space Weather Prediction Center"
    assert "kp" in body["products"]
    assert "alerts" in body["products"]


def test_kp_endpoint_returns_normalised_feed(monkeypatch):
    space_weather.clear_cache()

    def fake_fetch(url):
        return [
            ["time_tag", "Kp", "a_running"],
            ["2026-11-16 00:00:00", "2.33", "7"],
            ["2026-11-16 03:00:00", "3.00", "9"],
        ]

    monkeypatch.setattr(space_weather, "_fetch_json", fake_fetch)

    app = FastAPI()
    app.include_router(space_weather.router, prefix="/weather")
    client = TestClient(app)

    response = client.get("/weather/kp?limit=1")

    assert response.status_code == 200
    body = response.json()
    assert body["product"] == "kp"
    assert body["record_count"] == 1
    assert body["records"][0]["Kp"] == "3.00"

    space_weather.clear_cache()


def test_provider_failure_returns_gateway_error(monkeypatch):
    space_weather.clear_cache()

    def failing_fetch(url):
        raise space_weather.SpaceWeatherProviderError("simulated outage")

    monkeypatch.setattr(space_weather, "_fetch_json", failing_fetch)

    app = FastAPI()
    app.include_router(space_weather.router, prefix="/weather")
    client = TestClient(app)

    response = client.get("/weather/kp")

    assert response.status_code == 502
    assert response.json()["detail"]["error"] == (
        "space_weather_provider_unavailable"
    )

    space_weather.clear_cache()