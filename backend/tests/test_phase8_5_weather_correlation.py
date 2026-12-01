from __future__ import annotations

from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from astroguard_api.space_intelligence import space_weather_correlation as engine


EVENT_TIME = datetime(2026, 11, 16, 12, 0, tzinfo=timezone.utc)


def make_event(**overrides):
    values = {
        "norad_id": 25544,
        "event_type": "unexpected_telemetry_deviation",
        "observed_at": EVENT_TIME,
        "severity": 3,
        "description": "Synthetic test event",
    }
    values.update(overrides)
    return engine.SatelliteAnomalyEvent(**values)


def make_products(kp="6", speed="650", bz="-7", timestamp="2026-11-16 12:00:00"):
    return {
        "kp": [{"time_tag": timestamp, "Kp": kp}],
        "plasma": [{"time_tag": timestamp, "speed": speed}],
        "mag": [{"time_tag": timestamp, "bz_gsm": bz}],
    }


def patch_products(monkeypatch, products):
    def fake_feed(product, limit):
        assert limit == 500
        return {
            "records": products.get(product, [])
        }

    monkeypatch.setattr(engine.space_weather, "_feed_response", fake_feed)


def test_evaluation_scores_three_correlated_indicators(monkeypatch):
    patch_products(
        monkeypatch,
        make_products(kp="6", speed="650", bz="-7"),
    )

    result = engine.evaluate_correlation(make_event())

    assert result["status"] == "evaluated"
    assert result["assessment"]["association_score"] == 55
    assert result["assessment"]["matched_products"] == 3
    assert result["assessment"]["confidence"] == 1.0
    assert result["assessment"]["association_band"] == "moderate"
    assert len(result["evidence"]) == 3


def test_strong_thresholds_are_capped_at_100(monkeypatch):
    patch_products(
        monkeypatch,
        make_products(kp="8", speed="800", bz="-15"),
    )

    result = engine.evaluate_correlation(make_event())

    assert result["assessment"]["association_score"] == 85
    assert result["assessment"]["association_band"] == "strong"


def test_quiet_conditions_produce_zero_score(monkeypatch):
    patch_products(
        monkeypatch,
        make_products(kp="2", speed="350", bz="3"),
    )

    result = engine.evaluate_correlation(make_event())

    assert result["assessment"]["association_score"] == 0
    assert result["assessment"]["association_band"] == "weak"
    assert result["evidence"] == []


def test_records_outside_three_hour_window_are_not_matched(monkeypatch):
    patch_products(
        monkeypatch,
        make_products(timestamp="2026-11-16 07:00:00"),
    )

    result = engine.evaluate_correlation(make_event())

    assert result["status"] == "insufficient_data"
    assert result["assessment"]["matched_products"] == 0
    assert result["assessment"]["confidence"] == 0
    assert result["assessment"]["association_band"] == "not_assessable"


def test_missing_product_reduces_coverage(monkeypatch):
    products = make_products(kp="6", speed="650", bz="-7")
    products["mag"] = []
    patch_products(monkeypatch, products)

    result = engine.evaluate_correlation(make_event())

    assert result["assessment"]["matched_products"] == 2
    assert result["assessment"]["data_coverage"] == round(2 / 3, 3)
    assert result["assessment"]["confidence"] < 1.0


def test_malformed_numeric_values_are_ignored(monkeypatch):
    patch_products(
        monkeypatch,
        make_products(kp="NaN", speed="invalid", bz="Infinity"),
    )

    result = engine.evaluate_correlation(make_event())

    assert result["assessment"]["association_score"] == 0
    assert result["assessment"]["matched_products"] == 0
    assert result["status"] == "insufficient_data"


def test_naive_event_timestamp_is_treated_as_utc():
    parsed = engine._normalise_datetime(
        datetime(2026, 11, 16, 12, 0)
    )

    assert parsed is not None
    assert parsed.tzinfo == timezone.utc


def test_nearest_record_selects_closest_observation():
    records = [
        {"time_tag": "2026-11-16 10:00:00", "Kp": "2"},
        {"time_tag": "2026-11-16 11:45:00", "Kp": "6"},
        {"time_tag": "2026-11-16 14:00:00", "Kp": "3"},
    ]

    record, distance = engine._nearest_record(records, EVENT_TIME)

    assert record is not None
    assert record["Kp"] == "6"
    assert distance == 900


def test_provider_failure_is_reported_without_crashing(monkeypatch):
    def failing_feed(product, limit):
        raise RuntimeError("simulated provider outage")

    monkeypatch.setattr(
        engine.space_weather,
        "_feed_response",
        failing_feed,
    )

    result = engine.evaluate_correlation(make_event())

    assert result["status"] == "insufficient_data"
    assert set(result["provider_errors"].keys()) == {
        "kp",
        "plasma",
        "mag",
    }


def test_api_health_route():
    app = FastAPI()
    app.include_router(engine.router, prefix="/correlation")
    client = TestClient(app)

    response = client.get("/correlation/health")

    assert response.status_code == 200
    assert response.json()["temporal_window_hours"] == 3


def test_api_evaluate_route(monkeypatch):
    patch_products(
        monkeypatch,
        make_products(kp="5", speed="550", bz="-6"),
    )

    app = FastAPI()
    app.include_router(engine.router, prefix="/correlation")
    client = TestClient(app)

    response = client.post(
        "/correlation/evaluate",
        json={
            "norad_id": 25544,
            "event_type": "telemetry_anomaly",
            "observed_at": "2026-11-16T12:00:00Z",
            "severity": 4,
            "description": "Synthetic event",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "evaluated"
    assert body["event"]["norad_id"] == 25544
    assert body["assessment"]["association_score"] == 55


def test_api_rejects_invalid_severity():
    app = FastAPI()
    app.include_router(engine.router, prefix="/correlation")
    client = TestClient(app)

    response = client.post(
        "/correlation/evaluate",
        json={
            "event_type": "telemetry_anomaly",
            "observed_at": "2026-11-16T12:00:00Z",
            "severity": 9,
        },
    )

    assert response.status_code == 422


def test_evidence_contains_traceable_observation_timestamp(monkeypatch):
    patch_products(
        monkeypatch,
        make_products(kp="5", speed="400", bz="2"),
    )

    result = engine.evaluate_correlation(make_event())

    assert len(result["evidence"]) == 1
    assert result["evidence"][0]["observation_time"] == (
        "2026-11-16 12:00:00"
    )
    assert result["evidence"][0]["metric"] == "Kp"


def test_score_never_exceeds_one_hundred(monkeypatch):
    patch_products(
        monkeypatch,
        make_products(kp="9", speed="1000", bz="-30"),
    )

    result = engine.evaluate_correlation(make_event())

    assert result["assessment"]["association_score"] <= 100