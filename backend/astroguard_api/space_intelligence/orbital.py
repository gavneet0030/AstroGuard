from __future__ import annotations
import math
from datetime import datetime, timezone, timedelta
from typing import Optional

try:
    from sgp4.api import Satrec
    SGP4_AVAILABLE = True
except ImportError:
    Satrec = None
    SGP4_AVAILABLE = False

EARTH_RADIUS_KM = 6378.137
WGS84_A = 6378.137
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)

def _utc(value: Optional[datetime] = None) -> datetime:
    value = value or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)

def julian_date(value: datetime) -> float:
    value = _utc(value)
    return value.timestamp() / 86400.0 + 2440587.5

def gmst_radians(jd: float) -> float:
    t = (jd - 2451545.0) / 36525.0
    degrees = (
        280.46061837
        + 360.98564736629 * (jd - 2451545.0)
        + 0.000387933 * t * t
        - t * t * t / 38710000.0
    )
    return math.radians(degrees % 360.0)

def teme_to_ecef(x: float, y: float, z: float, jd: float) -> tuple[float, float, float]:
    theta = gmst_radians(jd)
    c, s = math.cos(theta), math.sin(theta)
    return c*x + s*y, -s*x + c*y, z

def ecef_to_geodetic(x: float, y: float, z: float) -> dict:
    lon = math.atan2(y, x)
    p = math.sqrt(x*x + y*y)
    lat = math.atan2(z, p * (1 - WGS84_E2))
    for _ in range(12):
        sin_lat = math.sin(lat)
        n = WGS84_A / math.sqrt(1 - WGS84_E2 * sin_lat*sin_lat)
        alt = p / max(math.cos(lat), 1e-12) - n
        lat = math.atan2(z, p * (1 - WGS84_E2 * n / (n + alt)))
    sin_lat = math.sin(lat)
    n = WGS84_A / math.sqrt(1 - WGS84_E2 * sin_lat*sin_lat)
    alt = p / max(math.cos(lat), 1e-12) - n
    return {
        "latitude": math.degrees(lat),
        "longitude": ((math.degrees(lon) + 180) % 360) - 180,
        "altitude_km": alt,
    }

def propagate_tle(line1: str, line2: str, at: Optional[datetime] = None) -> dict:
    if not SGP4_AVAILABLE:
        raise RuntimeError("SGP4 dependency missing. Install requirements-phase8.txt.")
    instant = _utc(at)
    jd = julian_date(instant)
    whole = math.floor(jd)
    fraction = jd - whole
    satellite = Satrec.twoline2rv(line1, line2)
    error, position, velocity = satellite.sgp4(whole, fraction)
    if error:
        raise RuntimeError(f"SGP4 propagation error code: {error}")
    x, y, z = position
    ex, ey, ez = teme_to_ecef(x, y, z, jd)
    geo = ecef_to_geodetic(ex, ey, ez)
    return {
        "timestamp": instant.isoformat(),
        "frame": "TEME transformed to approximate Earth-fixed coordinates using GMST",
        "position_teme_km": {"x": x, "y": y, "z": z},
        "velocity_teme_km_s": {
            "x": velocity[0], "y": velocity[1], "z": velocity[2]
        },
        "latitude": geo["latitude"],
        "longitude": geo["longitude"],
        "altitude_km": geo["altitude_km"],
        "source": "SGP4",
    }

def elevation_deg(
    satellite_ecef: tuple[float, float, float],
    latitude: float,
    longitude: float,
    altitude_m: float = 0,
) -> float:
    lat, lon = math.radians(latitude), math.radians(longitude)
    alt = altitude_m / 1000.0
    n = WGS84_A / math.sqrt(1 - WGS84_E2 * math.sin(lat)**2)
    ox = (n + alt) * math.cos(lat) * math.cos(lon)
    oy = (n + alt) * math.cos(lat) * math.sin(lon)
    oz = (n * (1 - WGS84_E2) + alt) * math.sin(lat)
    dx, dy, dz = (
        satellite_ecef[0] - ox,
        satellite_ecef[1] - oy,
        satellite_ecef[2] - oz,
    )
    east = -math.sin(lon)*dx + math.cos(lon)*dy
    north = (
        -math.sin(lat)*math.cos(lon)*dx
        - math.sin(lat)*math.sin(lon)*dy
        + math.cos(lat)*dz
    )
    up = (
        math.cos(lat)*math.cos(lon)*dx
        + math.cos(lat)*math.sin(lon)*dy
        + math.sin(lat)*dz
    )
    return math.degrees(math.atan2(up, math.sqrt(east*east + north*north)))

def predict_passes(
    line1: str,
    line2: str,
    latitude: float,
    longitude: float,
    altitude_m: float = 0,
    hours: int = 24,
    minimum_elevation_deg: float = 10,
    step_seconds: int = 30,
) -> list[dict]:
    start = _utc()
    end = start + timedelta(hours=hours)
    passes = []
    active = None
    maximum = -90.0
    maximum_at = None
    current = start
    while current <= end:
        jd = julian_date(current)
        whole = math.floor(jd)
        error, position, _ = Satrec.twoline2rv(line1, line2).sgp4(whole, jd-whole)
        if error:
            current += timedelta(seconds=step_seconds)
            continue
        ecef = teme_to_ecef(*position, jd)
        elev = elevation_deg(ecef, latitude, longitude, altitude_m)
        if elev >= minimum_elevation_deg:
            if active is None:
                active = current
                maximum = elev
                maximum_at = current
            elif elev > maximum:
                maximum = elev
                maximum_at = current
        elif active is not None:
            passes.append({
                "start": active.isoformat(),
                "end": current.isoformat(),
                "maximum_elevation_deg": round(maximum, 2),
                "maximum_elevation_at": maximum_at.isoformat(),
                "prediction_resolution_seconds": step_seconds,
                "method": "SGP4 sampled pass prediction",
            })
            active = None
        current += timedelta(seconds=step_seconds)
    if active is not None:
        passes.append({
            "start": active.isoformat(),
            "end": end.isoformat(),
            "maximum_elevation_deg": round(maximum, 2),
            "maximum_elevation_at": maximum_at.isoformat(),
            "prediction_resolution_seconds": step_seconds,
            "method": "SGP4 sampled pass prediction",
        })
    return passes