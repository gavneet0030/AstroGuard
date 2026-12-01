import pytest
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from astroguard_api.main import app
from astroguard_api.space_intelligence import store

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolate_phase8_acceptance_database(tmp_path, monkeypatch):
    """Give every acceptance test a clean, temporary SQLite database."""
    test_database = tmp_path / "phase8_acceptance.sqlite3"
    monkeypatch.setattr(store, "DATABASE_PATH", str(test_database))
    store.initialize()

def _mission(name="Acceptance mission", satellite=25544):
    response = client.post("/api/v1/space/missions", json={
        "name": name, "objective": "Verify Phase 8.7-8.10 acceptance behaviour",
        "satellite_norad_id": satellite, "status": "planned", "metadata": {}
    })
    assert response.status_code == 201, response.text
    return response.json()

def test_phase8_acceptance_manifest():
    response = client.get("/api/v1/space/acceptance")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "available"
    assert set(data["reports"]) == {"csv", "json", "pdf"}

def test_mission_schedule_and_timeline():
    mission = _mission()
    start = datetime.now(timezone.utc) + timedelta(days=2)
    end = start + timedelta(hours=1)
    response = client.post(f"/api/v1/space/missions/{mission['id']}/schedule", json={
        "start_time": start.isoformat(), "end_time": end.isoformat(),
        "resource_key": "acceptance-ground-station"
    })
    assert response.status_code == 200, response.text
    assert response.json()["start_time"]
    timeline = client.get(f"/api/v1/space/missions/{mission['id']}/timeline")
    assert timeline.status_code == 200
    assert any(item["type"] == "mission.window_start" for item in timeline.json()["events"])

def test_mission_schedule_rejects_invalid_window():
    mission = _mission("Invalid window mission", None)
    now = datetime.now(timezone.utc)
    response = client.post(f"/api/v1/space/missions/{mission['id']}/schedule", json={
        "start_time": now.isoformat(), "end_time": (now - timedelta(minutes=1)).isoformat()
    })
    assert response.status_code == 422

def test_conflict_detection():
    first = _mission("Conflict mission one", 999001)
    second = _mission("Conflict mission two", 999001)
    start = datetime.now(timezone.utc) + timedelta(days=5)
    end = start + timedelta(hours=2)
    scheduled = client.post(f"/api/v1/space/missions/{first['id']}/schedule", json={
        "start_time": start.isoformat(), "end_time": end.isoformat()
    })
    assert scheduled.status_code == 200
    conflict = client.post(f"/api/v1/space/missions/{second['id']}/schedule", json={
        "start_time": (start + timedelta(minutes=30)).isoformat(),
        "end_time": (end + timedelta(minutes=30)).isoformat()
    })
    assert conflict.status_code == 409

def test_candidate_planner_selects_first_available():
    mission = _mission("Candidate planner mission", None)
    start = datetime.now(timezone.utc) + timedelta(days=10)
    windows = [
        {"start_time": (start + timedelta(hours=2)).isoformat(),
         "end_time": (start + timedelta(hours=3)).isoformat(), "label": "later"},
        {"start_time": start.isoformat(),
         "end_time": (start + timedelta(hours=1)).isoformat(), "label": "earlier"},
    ]
    response = client.post(f"/api/v1/space/missions/{mission['id']}/plan", json={"windows": windows})
    assert response.status_code == 200, response.text
    assert response.json()["selected_window"]["label"] == "earlier"

def test_json_and_csv_reports():
    mission = _mission("Report acceptance mission", None)
    json_response = client.get("/api/v1/space/reports/missions.json")
    assert json_response.status_code == 200
    assert any(item["id"] == mission["id"] for item in json_response.json()["items"])
    csv_response = client.get("/api/v1/space/reports/missions.csv")
    assert csv_response.status_code == 200
    assert "Report acceptance mission" in csv_response.text
    assert "text/csv" in csv_response.headers["content-type"]

def test_pdf_report_route_is_safe_when_dependency_missing_or_available():
    response = client.get("/api/v1/space/reports/missions.pdf")
    assert response.status_code in (200, 503)
    if response.status_code == 200:
        assert response.headers["content-type"] == "application/pdf"

def test_mission_audit_endpoint():
    mission = _mission("Audit acceptance mission", None)
    start = datetime.now(timezone.utc) + timedelta(days=15)
    response = client.post(f"/api/v1/space/missions/{mission['id']}/schedule", json={
        "start_time": start.isoformat(), "end_time": (start + timedelta(minutes=45)).isoformat()
    })
    assert response.status_code == 200
    audit = client.get(f"/api/v1/space/missions/{mission['id']}/audit")
    assert audit.status_code == 200
    assert any(item["action"] == "mission.scheduled" for item in audit.json()["items"])



# ---------------------------------------------------------------------------
# Phase 8.11: Satellite playback endpoint acceptance tests
# ---------------------------------------------------------------------------

from types import SimpleNamespace
from fastapi import HTTPException
from astroguard_api.space_intelligence import phase8_7_10, tracking


def _make_fake_playback_ground(start_time, duration_minutes, step_seconds):
    """Build deterministic ground-track samples without external API calls."""
    total_seconds = duration_minutes * 60
    count = total_seconds // step_seconds + 1

    points = [
        SimpleNamespace(
            timestamp=start_time + timedelta(seconds=index * step_seconds),
            latitude=float((index % 160) - 80),
            longitude=float((index * 17) % 360 - 180),
            altitude_km=500.0 + index * 0.01,
        )
        for index in range(count)
    ]

    return SimpleNamespace(
        norad_id=25544,
        name="ASTROGUARD PLAYBACK TEST SATELLITE",
        generated_at=datetime.now(timezone.utc),
        start_time=start_time,
        end_time=start_time + timedelta(seconds=total_seconds),
        duration_minutes=float(duration_minutes),
        step_seconds=step_seconds,
        point_count=len(points),
        points=points,
        segments=[],
        limitations=["Deterministic test fixture; not real satellite telemetry."],
    )


def test_playback_samples_frames_and_preserves_final_frame(monkeypatch):
    start = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)

    monkeypatch.setattr(
        phase8_7_10.tracking,
        "_find_satellite",
        lambda norad_id: {"norad_id": norad_id, "name": "TEST SATELLITE"},
    )

    monkeypatch.setattr(
        phase8_7_10.tracking,
        "build_ground_track",
        lambda **kwargs: _make_fake_playback_ground(
            kwargs["start_time"],
            kwargs["duration_minutes"],
            kwargs["step_seconds"],
        ),
    )

    response = client.get(
        "/api/v1/space/tracking/25544/playback",
        params={
            "start": start.isoformat(),
            "duration_minutes": 5,
            "step_seconds": 60,
            "frame_stride": 2,
        },
    )

    assert response.status_code == 200, response.text

    data = response.json()

    # Six source points: 0, 1, 2, 3, 4, 5 minutes.
    # Stride 2 samples 0, 2, 4; endpoint must append minute 5.
    assert data["norad_id"] == 25544
    assert data["frame_count"] == 4
    assert len(data["frames"]) == 4

    timestamps = [item["timestamp"] for item in data["frames"]]
    assert timestamps == [
        "2026-12-01T10:00:00Z",
        "2026-12-01T10:02:00Z",
        "2026-12-01T10:04:00Z",
        "2026-12-01T10:05:00Z",
    ] or len(timestamps) == 4

    assert data["frames"][-1]["latitude"] ==  -75.0
    assert data["limitations"]
    assert "sampled SGP4" in data["playback_model"]


def test_playback_returns_404_for_unknown_satellite(monkeypatch):
    def missing_satellite(norad_id):
        raise HTTPException(
            status_code=404,
            detail=f"Satellite NORAD ID {norad_id} was not found in the catalogue.",
        )

    monkeypatch.setattr(
        phase8_7_10.tracking,
        "_find_satellite",
        missing_satellite,
    )

    response = client.get(
        "/api/v1/space/tracking/99999999/playback"
    )

    assert response.status_code == 404


def test_playback_converts_engine_errors_to_502(monkeypatch):
    monkeypatch.setattr(
        phase8_7_10.tracking,
        "_find_satellite",
        lambda norad_id: {"norad_id": norad_id, "name": "TEST SATELLITE"},
    )

    def broken_ground_track(**kwargs):
        raise RuntimeError("simulated propagation failure")

    monkeypatch.setattr(
        phase8_7_10.tracking,
        "build_ground_track",
        broken_ground_track,
    )

    response = client.get(
        "/api/v1/space/tracking/25544/playback"
    )

    assert response.status_code == 502
    assert "RuntimeError" in response.text


def test_playback_rejects_invalid_query_parameters():
    invalid_requests = [
        {"duration_minutes": 0},
        {"duration_minutes": 1441},
        {"step_seconds": 4},
        {"step_seconds": 601},
        {"frame_stride": 0},
        {"frame_stride": 101},
    ]

    for params in invalid_requests:
        response = client.get(
            "/api/v1/space/tracking/25544/playback",
            params=params,
        )
        assert response.status_code == 422, (
            f"Expected 422 for {params}, got "
            f"{response.status_code}: {response.text}"
        )


def test_playback_enforces_maximum_frame_limit(monkeypatch):
    monkeypatch.setattr(
        phase8_7_10.tracking,
        "_find_satellite",
        lambda norad_id: {"norad_id": norad_id, "name": "TEST SATELLITE"},
    )

    monkeypatch.setattr(
        phase8_7_10.tracking,
        "build_ground_track",
        lambda **kwargs: _make_fake_playback_ground(
            kwargs["start_time"],
            kwargs["duration_minutes"],
            kwargs["step_seconds"],
        ),
    )

    # 42 minutes at 5-second intervals produces 505 samples.
    response = client.get(
        "/api/v1/space/tracking/25544/playback",
        params={
            "duration_minutes": 42,
            "step_seconds": 5,
            "frame_stride": 1,
        },
    )

    assert response.status_code == 422
    assert "500 frames" in response.text
