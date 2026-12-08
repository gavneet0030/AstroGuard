from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from astroguard_api.space_intelligence import tracking


# Publicly documented Vanguard 1 TLE test fixture.
# Tests use deterministic fixture data and do not call CelesTrak.
VANGUARD_TLE = {
    "norad_id": 5,
    "name": "VANGUARD 1",
    "line1": "1 00005U 58002B   00179.78495062  .00000023  00000-0  28098-4 0  4753",
    "line2": "2 00005  34.2682 348.7242 1859667 331.7664  19.3264 10.82419157413667",
    "source": "test-fixture",
}


def test_utc_adds_timezone_to_naive_datetime():
    value = datetime(2026, 1, 1, 12, 0, 0)
    result = tracking._utc(value)

    assert result.tzinfo == timezone.utc
    assert result.hour == 12


def test_utc_converts_offset_to_utc():
    from datetime import timedelta as td

    offset = timezone(td(hours=5, minutes=30))
    value = datetime(2026, 1, 1, 12, 0, tzinfo=offset)

    result = tracking._utc(value)

    assert result.hour == 6
    assert result.minute == 30
    assert result.tzinfo == timezone.utc


def test_longitude_normalisation():
    assert tracking._normalise_longitude(190.0) == pytest.approx(-170.0)
    assert tracking._normalise_longitude(-190.0) == pytest.approx(170.0)
    assert tracking._normalise_longitude(0.0) == pytest.approx(0.0)


def test_equator_and_prime_meridian_ecef_conversion():
    latitude, longitude, altitude = tracking.ecef_to_geodetic(
        tracking.WGS84_A_KM,
        0.0,
        0.0,
    )

    assert latitude == pytest.approx(0.0, abs=1e-7)
    assert longitude == pytest.approx(0.0, abs=1e-7)
    assert altitude == pytest.approx(0.0, abs=1e-6)


def test_ecef_conversion_at_north_pole():
    polar_radius = tracking.WGS84_A_KM * math.sqrt(
        1.0 - tracking.WGS84_E2
    )

    latitude, longitude, altitude = tracking.ecef_to_geodetic(
        0.0,
        0.0,
        polar_radius + 1.0,
    )

    assert latitude == pytest.approx(90.0, abs=1e-7)
    assert longitude == pytest.approx(0.0)
    assert altitude == pytest.approx(1.0, abs=1e-6)


def test_ecef_conversion_at_south_pole():
    polar_radius = tracking.WGS84_A_KM * math.sqrt(
        1.0 - tracking.WGS84_E2
    )

    latitude, _, altitude = tracking.ecef_to_geodetic(
        0.0,
        0.0,
        -(polar_radius + 2.0),
    )

    assert latitude == pytest.approx(-90.0, abs=1e-7)
    assert altitude == pytest.approx(2.0, abs=1e-6)


def test_teme_to_ecef_preserves_vector_norm():
    position = (7000.0, 100.0, 200.0)
    velocity = (0.1, 7.5, 1.0)

    jd, fraction = tracking._to_julian(
        datetime(2026, 1, 1, tzinfo=timezone.utc)
    )

    ecef_position, ecef_velocity = tracking.teme_to_ecef(
        position,
        velocity,
        jd,
        fraction,
    )

    original_norm = math.sqrt(sum(value * value for value in position))
    transformed_norm = math.sqrt(
        sum(value * value for value in ecef_position)
    )

    assert transformed_norm == pytest.approx(original_norm, rel=1e-10)
    assert ecef_velocity is not None


def test_teme_to_ecef_without_velocity():
    jd, fraction = tracking._to_julian(
        datetime(2026, 1, 1, tzinfo=timezone.utc)
    )

    position, velocity = tracking.teme_to_ecef(
        (7000.0, 0.0, 0.0),
        None,
        jd,
        fraction,
    )

    assert len(position) == 3
    assert velocity is None


def test_track_parameter_validation_accepts_normal_request():
    tracking._validate_track_parameters(
        duration_minutes=90,
        step_seconds=60,
    )


@pytest.mark.parametrize(
    "duration,step",
    [
        (0, 60),
        (-1, 60),
        (1441, 60),
        (60, 0),
        (60, 4),
        (60, 601),
    ],
)
def test_track_parameter_validation_rejects_invalid_values(duration, step):
    with pytest.raises(HTTPException):
        tracking._validate_track_parameters(duration, step)


def test_track_point_limit_is_enforced():
    with pytest.raises(HTTPException):
        tracking._validate_track_parameters(
            duration_minutes=1440,
            step_seconds=5,
        )


def test_dateline_split_creates_two_segments():
    from astroguard_api.space_intelligence.tracking import GroundTrackPoint

    points = [
        GroundTrackPoint(
            timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
            latitude=0.0,
            longitude=170.0,
            altitude_km=500.0,
            position_ecef_km={"x": 1.0, "y": 2.0, "z": 3.0},
        ),
        GroundTrackPoint(
            timestamp=datetime(2026, 1, 1, 0, 1, tzinfo=timezone.utc),
            latitude=1.0,
            longitude=179.0,
            altitude_km=500.0,
            position_ecef_km={"x": 1.0, "y": 2.0, "z": 3.0},
        ),
        GroundTrackPoint(
            timestamp=datetime(2026, 1, 1, 0, 2, tzinfo=timezone.utc),
            latitude=2.0,
            longitude=-179.0,
            altitude_km=500.0,
            position_ecef_km={"x": 1.0, "y": 2.0, "z": 3.0},
        ),
    ]

    segments = tracking._split_dateline(points)

    assert len(segments) == 2
    assert len(segments[0].points) == 2
    assert len(segments[1].points) == 1


def test_dateline_split_keeps_continuous_track_together():
    from astroguard_api.space_intelligence.tracking import GroundTrackPoint

    points = []

    for index, longitude in enumerate((10.0, 20.0, 30.0, 40.0)):
        points.append(
            GroundTrackPoint(
                timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc)
                + timedelta(minutes=index),
                latitude=float(index),
                longitude=longitude,
                altitude_km=500.0,
                position_ecef_km={"x": 1.0, "y": 2.0, "z": 3.0},
            )
        )

    segments = tracking._split_dateline(points)

    assert len(segments) == 1
    assert len(segments[0].points) == 4


def test_catalog_record_extraction_supports_list():
    records = tracking._extract_catalog_records([VANGUARD_TLE])

    assert len(records) == 1
    assert records[0]["norad_id"] == 5


def test_catalog_record_extraction_supports_wrapped_list():
    records = tracking._extract_catalog_records(
        {"satellites": [VANGUARD_TLE]}
    )

    assert len(records) == 1
    assert records[0]["name"] == "VANGUARD 1"


def test_tracking_catalog_accepts_provider_records_envelope(monkeypatch):
    monkeypatch.setattr(
        tracking,
        "get_satellite_catalog",
        lambda: {"records": [VANGUARD_TLE]},
    )

    result = tracking.tracking_catalog(limit=1)

    assert result.count == 1
    assert result.items[0].norad_id == 5
    assert result.items[0].name == "VANGUARD 1"


def test_catalog_record_extraction_handles_none():
    assert tracking._extract_catalog_records(None) == []


def test_catalog_record_extraction_ignores_unrecognised_shape():
    assert tracking._extract_catalog_records("invalid") == []


def test_record_norad_id_accepts_numeric_string():
    assert tracking._record_norad_id(
        {"norad_id": "25544"}
    ) == 25544


def test_record_norad_id_rejects_invalid_value():
    assert tracking._record_norad_id(
        {"norad_id": "not-a-number"}
    ) is None


def test_extract_tle_accepts_valid_fixture():
    line1, line2 = tracking._extract_tle(VANGUARD_TLE)

    assert line1.startswith("1 ")
    assert line2.startswith("2 ")


def test_extract_tle_rejects_missing_lines():
    with pytest.raises(HTTPException):
        tracking._extract_tle({"norad_id": 5})


def test_extract_tle_rejects_invalid_prefix():
    with pytest.raises(HTTPException):
        tracking._extract_tle(
            {
                "line1": "X " + VANGUARD_TLE["line1"][2:],
                "line2": VANGUARD_TLE["line2"],
            }
        )


def test_tle_epoch_parses_expected_year():
    epoch = tracking._tle_epoch(VANGUARD_TLE["line1"])

    assert epoch is not None
    assert epoch.year == 2000
    assert epoch.tzinfo == timezone.utc


def test_satellite_name_uses_fallback():
    assert tracking._satellite_name({}, 12345) == "NORAD 12345"


def test_satellite_name_uses_catalogue_name():
    assert tracking._satellite_name(
        {"name": "ISS"},
        25544,
    ) == "ISS"


def test_sgp4_propagation_returns_valid_state():
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)

    state = tracking._propagate(
        VANGUARD_TLE,
        5,
        timestamp,
    )

    assert state["norad_id"] == 5
    assert state["name"] == "VANGUARD 1"
    assert -90.0 <= state["latitude"] <= 90.0
    assert -180.0 <= state["longitude"] <= 180.0
    assert state["altitude_km"] > 0.0
    assert state["sgp4_error"] == 0
    assert state["position_teme_km"]["x"] != 0.0


def test_sgp4_propagation_preserves_catalog_source():
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    record = {
        **VANGUARD_TLE,
        "source": "CelesTrak stations fallback",
    }

    state = tracking._propagate(record, 5, timestamp)

    assert state["source"] == "CelesTrak stations fallback TLE + SGP4"


def test_sgp4_propagation_uses_aware_utc_timestamp():
    timestamp = datetime(
        2026, 1, 1, 12, 0,
        tzinfo=timezone(timedelta(hours=5, minutes=30)),
    )

    state = tracking._propagate(VANGUARD_TLE, 5, timestamp)

    assert state["timestamp"].hour == 6
    assert state["timestamp"].minute == 30
    assert state["timestamp"].tzinfo == timezone.utc


def test_build_ground_track_has_expected_number_of_samples():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    result = tracking.build_ground_track(
        record=VANGUARD_TLE,
        norad_id=5,
        start_time=start,
        duration_minutes=10,
        step_seconds=60,
    )

    assert result.norad_id == 5
    assert result.point_count == len(result.points)
    assert result.point_count == 11
    assert result.points[0].timestamp == start
    assert result.points[-1].timestamp == start + timedelta(minutes=10)


def test_build_ground_track_includes_exact_end_time():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    result = tracking.build_ground_track(
        record=VANGUARD_TLE,
        norad_id=5,
        start_time=start,
        duration_minutes=7,
        step_seconds=60,
    )

    assert result.points[-1].timestamp == start + timedelta(minutes=7)


def test_build_ground_track_records_history():
    tracking._TRACK_HISTORY.clear()

    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    tracking.build_ground_track(
        record=VANGUARD_TLE,
        norad_id=5,
        start_time=start,
        duration_minutes=3,
        step_seconds=60,
    )

    history = tracking.satellite_tracking_history(5, limit=10)

    assert history.norad_id == 5
    assert history.count == 4
    assert all(item.norad_id == 5 for item in history.entries)


def test_history_clear_removes_entries():
    tracking._TRACK_HISTORY.clear()

    state = tracking._propagate(
        VANGUARD_TLE,
        5,
        datetime(2026, 1, 1, tzinfo=timezone.utc),
    )

    tracking._remember_state(state)

    response = tracking.clear_tracking_history(5)

    assert response["cleared"] is True
    assert response["previous_count"] == 1

    history = tracking.satellite_tracking_history(5, limit=10)
    assert history.count == 0


def test_history_is_bounded():
    tracking._TRACK_HISTORY.clear()

    for index in range(tracking.MAX_HISTORY_PER_SATELLITE + 25):
        state = tracking._propagate(
            VANGUARD_TLE,
            5,
            datetime(2026, 1, 1, tzinfo=timezone.utc)
            + timedelta(seconds=index),
        )
        tracking._remember_state(state)

    history = tracking.satellite_tracking_history(
        5,
        limit=tracking.MAX_HISTORY_PER_SATELLITE,
    )

    assert history.count == tracking.MAX_HISTORY_PER_SATELLITE
    assert history.capacity == tracking.MAX_HISTORY_PER_SATELLITE


def test_tracking_health_reports_engine():
    result = tracking.tracking_health()

    assert result.status == "ok"
    assert result.propagator == "SGP4"
    assert result.history_capacity_per_satellite > 0


def test_router_has_expected_endpoints():
    paths = {
        route.path
        for route in tracking.router.routes
    }

    assert "/tracking/health" in paths or "/health" in paths
    assert "/tracking/catalog" in paths or "/catalog" in paths


def test_ground_track_response_contains_limitations():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    result = tracking.build_ground_track(
        record=VANGUARD_TLE,
        norad_id=5,
        start_time=start,
        duration_minutes=2,
        step_seconds=60,
    )

    assert result.limitations
    assert any("GMST" in item for item in result.limitations)
    assert result.method.startswith("SGP4")