from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from astroguard_api.database.base import Base, get_db
from astroguard_api.database.models import AuditEvent, SatelliteAnomalyEventRecord
from astroguard_api.main import app
from astroguard_api.ml_engine.inference.service import InferenceService
from astroguard_api.space_intelligence import anomaly_intelligence

@pytest.fixture()
def client(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    def override_db():
        with factory() as session:
            yield session
    app.dependency_overrides[get_db] = override_db
    def predict(self, channel, model, features):
        return {"predictions": [1], "scores": [0.83]}
    monkeypatch.setattr(InferenceService, "predict", predict)
    monkeypatch.setattr(anomaly_intelligence, "evaluate_correlation", lambda event: {
        "status": "evaluated",
        "assessment": {"association_score": 25, "association_band": "moderate"},
        "evidence": [],
        "limitations": ["Heuristic association, not probability."],
    })
    with TestClient(app) as api:
        yield api, factory
    app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=engine)
    engine.dispose()

def request_body(**changes):
    data = {
        "channel": "a-1", "model": "isolation_forest",
        "features": [0.1, 0.2, 0.3], "norad_id": 25544,
        "event_type": "telemetry_deviation",
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "severity": 3, "description": "Synthetic test event",
        "telemetry": {"temperature": 24.1}, "include_space_weather": True,
    }
    data.update(changes)
    return data

def test_evaluate_persists_anomaly_and_audit_atomically(client):
    api, factory = client
    response = api.post("/api/v1/space/anomalies/evaluate", json=request_body())
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["prediction"] == 1 and body["anomaly_score"] == pytest.approx(0.83)
    assert body["correlation"]["status"] == "evaluated"
    with factory() as db:
        rows = list(db.scalars(select(SatelliteAnomalyEventRecord)).all())
        audits = list(db.scalars(select(AuditEvent)).all())
        assert len(rows) == 1 and len(audits) == 1
        assert audits[0].event_type == "satellite.anomaly.evaluated"
        assert audits[0].resource_id == rows[0].id

def test_correlation_can_be_skipped(client):
    api, _ = client
    response = api.post("/api/v1/space/anomalies/evaluate", json=request_body(include_space_weather=False))
    assert response.status_code == 201
    assert response.json()["correlation"]["status"] == "not_requested"

def test_noaa_failure_does_not_discard_model_result(client, monkeypatch):
    api, _ = client
    def unavailable(event):
        raise RuntimeError("synthetic provider outage")
    monkeypatch.setattr(anomaly_intelligence, "evaluate_correlation", unavailable)
    response = api.post("/api/v1/space/anomalies/evaluate", json=request_body())
    assert response.status_code == 201
    assert response.json()["prediction"] == 1
    assert response.json()["correlation"]["status"] == "unavailable"

def test_list_filter_and_detail(client):
    api, _ = client
    created = api.post("/api/v1/space/anomalies/evaluate", json=request_body())
    event_id = created.json()["id"]
    listed = api.get("/api/v1/space/anomalies?channel=a-1&norad_id=25544")
    assert listed.status_code == 200 and len(listed.json()) == 1
    assert api.get(f"/api/v1/space/anomalies/{event_id}").status_code == 200
    assert api.get("/api/v1/space/anomalies/not-found").status_code == 404

@pytest.mark.parametrize("changes", [
    {"observed_at": "2026-11-16T10:00:00"},
    {"channel": "unknown"},
    {"severity": 9},
    {"features": [0.1, "NaN"]},
])
def test_invalid_request_rejected(client, changes):
    api, _ = client
    response = api.post("/api/v1/space/anomalies/evaluate", json=request_body(**changes))
    assert response.status_code == 422

def test_missing_model_artifact_returns_503(client, monkeypatch):
    api, _ = client
    def missing(self, channel, model, features):
        raise FileNotFoundError("not exposed")
    monkeypatch.setattr(InferenceService, "predict", missing)
    response = api.post("/api/v1/space/anomalies/evaluate", json=request_body())
    assert response.status_code == 503

def test_health(client):
    api, _ = client
    response = api.get("/api/v1/space/anomalies/health")
    assert response.status_code == 200
    assert response.json()["audit_trail"] is True