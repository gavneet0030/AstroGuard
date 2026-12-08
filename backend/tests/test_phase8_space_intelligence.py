from datetime import datetime, timezone
import json
import os
import tempfile
import pytest

from astroguard_api.space_intelligence import providers
from astroguard_api.space_intelligence.providers import parse_tle_catalog
from astroguard_api.space_intelligence.orbital import (
    julian_date, gmst_radians, ecef_to_geodetic, elevation_deg
)

def test_parse_tle_catalog_accepts_three_line_records():
    text = "\n".join([
        "ISS (ZARYA)",
        "1 25544U 98067A   24001.50000000  .00016717  00000+0  30145-3 0  9990",
        "2 25544  51.6416  20.0000 0005000  30.0000 330.0000 15.50000000430000",
    ])
    records = parse_tle_catalog(text)
    assert len(records) == 1
    assert records[0]["norad_id"] == 25544
    assert records[0]["name"] == "ISS (ZARYA)"

def test_parse_tle_catalog_rejects_invalid_lines():
    assert parse_tle_catalog("not a tle\nrandom\ntext") == []

def test_catalog_falls_back_to_real_station_tles_and_preserves_source(monkeypatch):
    tle = "\n".join([
        "ISS (ZARYA)",
        "1 25544U 98067A   24001.50000000  .00016717  00000+0  30145-3 0  9990",
        "2 25544  51.6416  20.0000 0005000  30.0000 330.0000 15.50000000430000",
    ])
    calls = []

    def fetch(url):
        calls.append(url)
        if url == providers.CELESTRAK_URL:
            raise RuntimeError("HTTP 403")
        return tle

    monkeypatch.setattr(providers, "_catalog_cache", {
        "fetched_at": 0.0,
        "records": [],
        "source": "CelesTrak",
    })
    monkeypatch.setattr(providers, "_fetch_text", fetch)

    result = providers.get_satellite_catalog(force_refresh=True)
    cached = providers.get_satellite_catalog()

    assert calls == [providers.CELESTRAK_URL, providers.CELESTRAK_STATIONS_URL]
    assert result["source"] == "CelesTrak stations fallback"
    assert result["records"][0]["source"] == "CelesTrak stations fallback"
    assert cached["source"] == "CelesTrak stations fallback"
    assert cached["cached"] is True


def test_catalog_surfaces_error_when_active_and_fallback_fail(monkeypatch):
    monkeypatch.setattr(providers, "_catalog_cache", {
        "fetched_at": 0.0,
        "records": [],
        "source": "CelesTrak",
    })

    def fail(_url):
        raise RuntimeError("HTTP 403")

    monkeypatch.setattr(providers, "_fetch_text", fail)

    with pytest.raises(RuntimeError, match="stations fallback also failed"):
        providers.get_satellite_catalog(force_refresh=True)

def test_julian_date_unix_epoch():
    value = datetime(1970, 1, 1, tzinfo=timezone.utc)
    assert abs(julian_date(value) - 2440587.5) < 1e-8

def test_gmst_is_finite():
    value = gmst_radians(2460000.5)
    assert 0 <= value < 2 * 3.141592653589793

def test_ecef_equator_origin():
    result = ecef_to_geodetic(6378.137, 0, 0)
    assert abs(result["latitude"]) < 1e-5
    assert abs(result["longitude"]) < 1e-5
    assert abs(result["altitude_km"]) < 0.01

def test_elevation_above_observer_is_positive():
    value = elevation_deg((7000, 0, 0), 0, 0, 0)
    assert value > 0

def test_elevation_below_horizon_is_negative():
    value = elevation_deg((-7000, 0, 0), 0, 0, 0)
    assert value < 0