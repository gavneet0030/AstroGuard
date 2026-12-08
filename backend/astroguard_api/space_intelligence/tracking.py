from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sgp4.api import Satrec, jday

try:
    from .providers import get_satellite_catalog
except ImportError:
    get_satellite_catalog = None


router = APIRouter(
    prefix="/tracking",
    tags=["Satellite Tracking"],
)

# WGS84 ellipsoid constants.
WGS84_A_KM = 6378.137
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)

EARTH_ROTATION_RAD_S = 7.29211514670698e-5

MAX_TRACK_DURATION_MINUTES = 1440
MAX_TRACK_STEP_SECONDS = 600
MIN_TRACK_STEP_SECONDS = 5
MAX_TRACK_POINTS = 2000
MAX_HISTORY_PER_SATELLITE = 500

_HISTORY_LOCK = threading.RLock()
_TRACK_HISTORY: dict[int, deque[dict[str, Any]]] = defaultdict(
    lambda: deque(maxlen=MAX_HISTORY_PER_SATELLITE)
)


class Vector3(BaseModel):
    x: float
    y: float
    z: float


class TrackingState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    norad_id: int
    name: str
    timestamp: datetime
    frame: str = "ECEF"
    latitude: float
    longitude: float
    altitude_km: float
    position_teme_km: Vector3
    position_ecef_km: Vector3
    velocity_teme_km_s: Vector3
    velocity_ecef_km_s: Vector3
    source: str = "CelesTrak TLE + SGP4"
    tle_epoch: Optional[datetime] = None
    sgp4_error: int = 0


class GroundTrackPoint(BaseModel):
    timestamp: datetime
    latitude: float
    longitude: float
    altitude_km: float
    position_ecef_km: Vector3


class GroundTrackSegment(BaseModel):
    segment_index: int
    points: list[GroundTrackPoint]


class GroundTrackResponse(BaseModel):
    norad_id: int
    name: str
    generated_at: datetime
    start_time: datetime
    end_time: datetime
    duration_minutes: float
    step_seconds: int
    point_count: int
    frame: str = "WGS84 geodetic / ECEF"
    method: str = "SGP4 propagation with GMST Earth rotation approximation"
    limitations: list[str]
    points: list[GroundTrackPoint]
    segments: list[GroundTrackSegment]


class TrackingHistoryResponse(BaseModel):
    norad_id: int
    count: int
    capacity: int
    entries: list[TrackingState]


class TrackingHealthResponse(BaseModel):
    status: str
    engine: str
    propagator: str
    coordinate_model: str
    history_capacity_per_satellite: int
    history_satellite_count: int


class TrackingCatalogItem(BaseModel):
    norad_id: int
    name: str
    source: str = "CelesTrak"
    tle_epoch: Optional[datetime] = None


class TrackingCatalogResponse(BaseModel):
    count: int
    items: list[TrackingCatalogItem]


def _utc(value: Optional[datetime] = None) -> datetime:
    """Return an aware UTC datetime."""
    if value is None:
        return datetime.now(timezone.utc)

    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def _to_julian(value: datetime) -> tuple[float, float]:
    """Convert an aware datetime into the split Julian date used by SGP4."""
    value = _utc(value)

    second = value.second + value.microsecond / 1_000_000.0

    return jday(
        value.year,
        value.month,
        value.day,
        value.hour,
        value.minute,
        second,
    )


def _gmst_radians(jd: float, fraction: float) -> float:
    """Greenwich Mean Sidereal Time approximation in radians."""
    full_jd = jd + fraction
    t = (full_jd - 2451545.0) / 36525.0

    degrees = (
        280.46061837
        + 360.98564736629 * (full_jd - 2451545.0)
        + 0.000387933 * t * t
        - (t * t * t) / 38710000.0
    )

    return math.radians(degrees % 360.0)


def teme_to_ecef(
    position_teme_km: tuple[float, float, float],
    velocity_teme_km_s: Optional[tuple[float, float, float]],
    jd: float,
    fraction: float,
) -> tuple[
    tuple[float, float, float],
    Optional[tuple[float, float, float]],
]:
    """
    Rotate TEME position into an approximate Earth-fixed frame.

    This implementation uses GMST and does not apply high-precision
    IAU Earth Orientation Parameters, polar motion or UT1 corrections.
    """
    theta = _gmst_radians(jd, fraction)
    cosine = math.cos(theta)
    sine = math.sin(theta)

    x, y, z = position_teme_km

    ecef_position = (
        cosine * x + sine * y,
        -sine * x + cosine * y,
        z,
    )

    if velocity_teme_km_s is None:
        return ecef_position, None

    vx, vy, vz = velocity_teme_km_s

    rotated_velocity = (
        cosine * vx + sine * vy,
        -sine * vx + cosine * vy,
        vz,
    )

    # Transform inertial velocity into a rotating Earth-fixed frame.
    omega_cross_r = (
        -EARTH_ROTATION_RAD_S * ecef_position[1],
        EARTH_ROTATION_RAD_S * ecef_position[0],
        0.0,
    )

    ecef_velocity = (
        rotated_velocity[0] - omega_cross_r[0],
        rotated_velocity[1] - omega_cross_r[1],
        rotated_velocity[2] - omega_cross_r[2],
    )

    return ecef_position, ecef_velocity


def ecef_to_geodetic(
    x_km: float,
    y_km: float,
    z_km: float,
) -> tuple[float, float, float]:
    """
    Convert ECEF coordinates into WGS84 geodetic latitude,
    longitude and ellipsoidal altitude.

    Uses iterative latitude refinement rather than a spherical Earth
    approximation.
    """
    longitude = math.atan2(y_km, x_km)
    horizontal = math.hypot(x_km, y_km)

    if horizontal < 1e-12:
        latitude = math.copysign(math.pi / 2.0, z_km)
        altitude = abs(z_km) - WGS84_A_KM * math.sqrt(1.0 - WGS84_E2)
        return (
            math.degrees(latitude),
            0.0,
            altitude,
        )

    latitude = math.atan2(
        z_km,
        horizontal * (1.0 - WGS84_E2),
    )

    altitude = 0.0

    for _ in range(12):
        sin_latitude = math.sin(latitude)
        prime_vertical = WGS84_A_KM / math.sqrt(
            1.0 - WGS84_E2 * sin_latitude * sin_latitude
        )

        cosine_latitude = math.cos(latitude)

        if abs(cosine_latitude) > 1e-12:
            altitude = horizontal / cosine_latitude - prime_vertical
        else:
            altitude = abs(z_km) - prime_vertical * (1.0 - WGS84_E2)

        denominator = prime_vertical + altitude

        if abs(denominator) < 1e-12:
            break

        next_latitude = math.atan2(
            z_km,
            horizontal * (
                1.0 - WGS84_E2 * prime_vertical / denominator
            ),
        )

        if abs(next_latitude - latitude) < 1e-13:
            latitude = next_latitude
            break

        latitude = next_latitude

    sin_latitude = math.sin(latitude)
    prime_vertical = WGS84_A_KM / math.sqrt(
        1.0 - WGS84_E2 * sin_latitude * sin_latitude
    )

    if abs(math.cos(latitude)) > 1e-12:
        altitude = horizontal / math.cos(latitude) - prime_vertical
    else:
        altitude = abs(z_km) - prime_vertical * (1.0 - WGS84_E2)

    return (
        math.degrees(latitude),
        math.degrees(longitude),
        altitude,
    )


def _normalise_longitude(longitude: float) -> float:
    """Normalise longitude into [-180, 180]."""
    result = ((longitude + 180.0) % 360.0) - 180.0

    if result == -180.0 and longitude > 0:
        return 180.0

    return result


def _object_to_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value

    if hasattr(value, "model_dump"):
        return value.model_dump()

    if hasattr(value, "dict"):
        return value.dict()

    if hasattr(value, "__dict__"):
        return dict(value.__dict__)

    return {}


def _extract_catalog_records(raw: Any) -> list[dict[str, Any]]:
    """Accept the provider's common list and wrapped-list response shapes."""
    if raw is None:
        return []

    if isinstance(raw, dict):
        for key in ("items", "records", "satellites", "data", "results"):
            if isinstance(raw.get(key), list):
                raw = raw[key]
                break

    if not isinstance(raw, (list, tuple)):
        return []

    records: list[dict[str, Any]] = []

    for item in raw:
        record = _object_to_dict(item)

        if record:
            records.append(record)

    return records


def _catalog() -> list[dict[str, Any]]:
    if get_satellite_catalog is None:
        raise HTTPException(
            status_code=503,
            detail="Satellite catalogue provider is unavailable.",
        )

    try:
        try:
            raw = get_satellite_catalog(limit=1000)
        except TypeError:
            raw = get_satellite_catalog()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Satellite catalogue provider failed: {type(exc).__name__}",
        ) from exc

    return _extract_catalog_records(raw)


def _record_norad_id(record: dict[str, Any]) -> Optional[int]:
    value = (
        record.get("norad_id")
        or record.get("noradId")
        or record.get("catalog_number")
        or record.get("satellite_number")
    )

    if value is None:
        return None

    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _find_satellite(norad_id: int) -> dict[str, Any]:
    for record in _catalog():
        if _record_norad_id(record) == norad_id:
            return record

    raise HTTPException(
        status_code=404,
        detail=f"Satellite NORAD ID {norad_id} was not found in the catalogue.",
    )


def _extract_tle(record: dict[str, Any]) -> tuple[str, str]:
    line1 = record.get("line1") or record.get("tle_line1")
    line2 = record.get("line2") or record.get("tle_line2")

    if not isinstance(line1, str) or not isinstance(line2, str):
        raise HTTPException(
            status_code=422,
            detail="Satellite catalogue record does not contain TLE line1 and line2.",
        )

    line1 = line1.strip()
    line2 = line2.strip()

    if not line1.startswith("1 ") or not line2.startswith("2 "):
        raise HTTPException(
            status_code=422,
            detail="Malformed TLE lines. Expected line prefixes '1 ' and '2 '.",
        )

    if len(line1) < 60 or len(line2) < 60:
        raise HTTPException(
            status_code=422,
            detail="TLE lines are shorter than the expected fixed-width format.",
        )

    return line1, line2


def _tle_epoch(line1: str) -> Optional[datetime]:
    try:
        year_short = int(line1[18:20])
        day_of_year = float(line1[20:32])

        year = 2000 + year_short if year_short < 57 else 1900 + year_short

        epoch = datetime(year, 1, 1, tzinfo=timezone.utc)
        return epoch + timedelta(days=day_of_year - 1.0)
    except (ValueError, IndexError, OverflowError):
        return None


def _satellite_name(record: dict[str, Any], norad_id: int) -> str:
    name = (
        record.get("name")
        or record.get("OBJECT_NAME")
        or record.get("object_name")
        or record.get("satellite_name")
    )

    if isinstance(name, str) and name.strip():
        return name.strip()

    return f"NORAD {norad_id}"


def _propagate(
    record: dict[str, Any],
    norad_id: int,
    timestamp: datetime,
) -> dict[str, Any]:
    timestamp = _utc(timestamp)
    line1, line2 = _extract_tle(record)

    try:
        satellite = Satrec.twoline2rv(line1, line2)
    except Exception as exc:
        raise HTTPException(
            status_code=422,
            detail=f"SGP4 could not parse the supplied TLE: {type(exc).__name__}",
        ) from exc

    jd, fraction = _to_julian(timestamp)

    error_code, position, velocity = satellite.sgp4(jd, fraction)

    if error_code != 0:
        raise HTTPException(
            status_code=422,
            detail=f"SGP4 propagation failed with error code {error_code}.",
        )

    position_teme = tuple(float(value) for value in position)
    velocity_teme = tuple(float(value) for value in velocity)

    position_ecef, velocity_ecef = teme_to_ecef(
        position_teme,
        velocity_teme,
        jd,
        fraction,
    )

    latitude, longitude, altitude = ecef_to_geodetic(*position_ecef)

    if velocity_ecef is None:
        raise RuntimeError("ECEF velocity transformation unexpectedly failed.")

    return {
        "norad_id": norad_id,
        "name": _satellite_name(record, norad_id),
        "timestamp": timestamp,
        "frame": "ECEF",
        "latitude": latitude,
        "longitude": _normalise_longitude(longitude),
        "altitude_km": altitude,
        "position_teme_km": {
            "x": position_teme[0],
            "y": position_teme[1],
            "z": position_teme[2],
        },
        "position_ecef_km": {
            "x": position_ecef[0],
            "y": position_ecef[1],
            "z": position_ecef[2],
        },
        "velocity_teme_km_s": {
            "x": velocity_teme[0],
            "y": velocity_teme[1],
            "z": velocity_teme[2],
        },
        "velocity_ecef_km_s": {
            "x": velocity_ecef[0],
            "y": velocity_ecef[1],
            "z": velocity_ecef[2],
        },
        "source": f"{record.get('source') or 'CelesTrak'} TLE + SGP4",
        "tle_epoch": _tle_epoch(line1),
        "sgp4_error": error_code,
    }


def _remember_state(state: dict[str, Any]) -> None:
    norad_id = int(state["norad_id"])

    with _HISTORY_LOCK:
        _TRACK_HISTORY[norad_id].append(state)


def _state_model(state: dict[str, Any]) -> TrackingState:
    return TrackingState.model_validate(state)


def _make_track_point(state: dict[str, Any]) -> GroundTrackPoint:
    return GroundTrackPoint(
        timestamp=state["timestamp"],
        latitude=state["latitude"],
        longitude=state["longitude"],
        altitude_km=state["altitude_km"],
        position_ecef_km=state["position_ecef_km"],
    )


def _split_dateline(
    points: list[GroundTrackPoint],
) -> list[GroundTrackSegment]:
    """
    Split a ground track when longitude jumps across the antimeridian.

    This prevents a map renderer from drawing a long line across the
    entire map between +179 and -179 degrees.
    """
    if not points:
        return []

    groups: list[list[GroundTrackPoint]] = []
    current: list[GroundTrackPoint] = [points[0]]

    for point in points[1:]:
        previous = current[-1]

        if abs(point.longitude - previous.longitude) > 180.0:
            if current:
                groups.append(current)

            current = [point]
        else:
            current.append(point)

    if current:
        groups.append(current)

    return [
        GroundTrackSegment(
            segment_index=index,
            points=group,
        )
        for index, group in enumerate(groups)
        if group
    ]


def _validate_track_parameters(
    duration_minutes: int,
    step_seconds: int,
) -> None:
    if duration_minutes < 1:
        raise HTTPException(
            status_code=422,
            detail="duration_minutes must be at least 1.",
        )

    if duration_minutes > MAX_TRACK_DURATION_MINUTES:
        raise HTTPException(
            status_code=422,
            detail=f"duration_minutes cannot exceed {MAX_TRACK_DURATION_MINUTES}.",
        )

    if step_seconds < MIN_TRACK_STEP_SECONDS:
        raise HTTPException(
            status_code=422,
            detail=f"step_seconds must be at least {MIN_TRACK_STEP_SECONDS}.",
        )

    if step_seconds > MAX_TRACK_STEP_SECONDS:
        raise HTTPException(
            status_code=422,
            detail=f"step_seconds cannot exceed {MAX_TRACK_STEP_SECONDS}.",
        )

    total_seconds = duration_minutes * 60
    estimated_points = math.ceil(total_seconds / step_seconds) + 1

    if estimated_points > MAX_TRACK_POINTS:
        raise HTTPException(
            status_code=422,
            detail=f"Requested track exceeds the {MAX_TRACK_POINTS}-point limit.",
        )


def build_ground_track(
    record: dict[str, Any],
    norad_id: int,
    start_time: datetime,
    duration_minutes: int,
    step_seconds: int,
) -> GroundTrackResponse:
    """Generate a bounded sequence of SGP4-propagated ground-track points."""
    _validate_track_parameters(duration_minutes, step_seconds)

    start_time = _utc(start_time)
    end_time = start_time + timedelta(minutes=duration_minutes)

    points: list[GroundTrackPoint] = []
    elapsed = 0

    while elapsed <= duration_minutes * 60:
        timestamp = start_time + timedelta(seconds=elapsed)

        state = _propagate(
            record=record,
            norad_id=norad_id,
            timestamp=timestamp,
        )

        point = _make_track_point(state)
        points.append(point)
        _remember_state(state)

        elapsed += step_seconds

    if points[-1].timestamp < end_time:
        final_state = _propagate(
            record=record,
            norad_id=norad_id,
            timestamp=end_time,
        )

        final_point = _make_track_point(final_state)
        points.append(final_point)
        _remember_state(final_state)

    segments = _split_dateline(points)

    return GroundTrackResponse(
        norad_id=norad_id,
        name=_satellite_name(record, norad_id),
        generated_at=datetime.now(timezone.utc),
        start_time=start_time,
        end_time=end_time,
        duration_minutes=float(duration_minutes),
        step_seconds=step_seconds,
        point_count=len(points),
        limitations=[
            "TLE accuracy depends on source quality and element age.",
            "TEME-to-ECEF uses a GMST approximation.",
            "No IAU Earth Orientation Parameters or polar-motion correction is applied.",
            "This output is suitable for visualisation and exploratory analysis, not precision navigation.",
            "Ground-track sampling is discrete and does not represent a continuous trajectory.",
        ],
        points=points,
        segments=segments,
    )


@router.get("/health", response_model=TrackingHealthResponse)
def tracking_health() -> TrackingHealthResponse:
    with _HISTORY_LOCK:
        satellite_count = len(_TRACK_HISTORY)

    return TrackingHealthResponse(
        status="ok",
        engine="AstroGuard Satellite Tracking Engine",
        propagator="SGP4",
        coordinate_model="TEME to approximate ECEF using GMST; WGS84 geodetic output",
        history_capacity_per_satellite=MAX_HISTORY_PER_SATELLITE,
        history_satellite_count=satellite_count,
    )


@router.get("/catalog", response_model=TrackingCatalogResponse)
def tracking_catalog(
    limit: int = Query(default=100, ge=1, le=1000),
) -> TrackingCatalogResponse:
    records = _catalog()
    items: list[TrackingCatalogItem] = []

    for record in records:
        norad_id = _record_norad_id(record)

        if norad_id is None:
            continue

        line1 = record.get("line1") or record.get("tle_line1")
        epoch = _tle_epoch(line1) if isinstance(line1, str) else None

        items.append(
            TrackingCatalogItem(
                norad_id=norad_id,
                name=_satellite_name(record, norad_id),
                source=str(record.get("source") or "CelesTrak"),
                tle_epoch=epoch,
            )
        )

        if len(items) >= limit:
            break

    return TrackingCatalogResponse(
        count=len(items),
        items=items,
    )


@router.get("/{norad_id}/state", response_model=TrackingState)
def satellite_state(
    norad_id: int,
    at: Optional[datetime] = Query(
        default=None,
        description="UTC or offset-aware ISO-8601 timestamp. Defaults to current UTC.",
    ),
) -> TrackingState:
    if norad_id < 1:
        raise HTTPException(status_code=422, detail="Invalid NORAD ID.")

    record = _find_satellite(norad_id)
    state = _propagate(record, norad_id, _utc(at))

    _remember_state(state)

    return _state_model(state)


@router.get(
    "/{norad_id}/ground-track",
    response_model=GroundTrackResponse,
)
def satellite_ground_track(
    norad_id: int,
    start: Optional[datetime] = Query(
        default=None,
        description="Track start time. Defaults to current UTC.",
    ),
    duration_minutes: int = Query(default=90, ge=1, le=1440),
    step_seconds: int = Query(default=60, ge=5, le=600),
) -> GroundTrackResponse:
    if norad_id < 1:
        raise HTTPException(status_code=422, detail="Invalid NORAD ID.")

    _validate_track_parameters(duration_minutes, step_seconds)

    record = _find_satellite(norad_id)

    return build_ground_track(
        record=record,
        norad_id=norad_id,
        start_time=_utc(start),
        duration_minutes=duration_minutes,
        step_seconds=step_seconds,
    )


@router.get(
    "/{norad_id}/history",
    response_model=TrackingHistoryResponse,
)
def satellite_tracking_history(
    norad_id: int,
    limit: int = Query(default=100, ge=1, le=MAX_HISTORY_PER_SATELLITE),
) -> TrackingHistoryResponse:
    if norad_id < 1:
        raise HTTPException(status_code=422, detail="Invalid NORAD ID.")

    with _HISTORY_LOCK:
        stored = list(_TRACK_HISTORY.get(norad_id, []))

    selected = stored[-limit:]

    return TrackingHistoryResponse(
        norad_id=norad_id,
        count=len(selected),
        capacity=MAX_HISTORY_PER_SATELLITE,
        entries=[_state_model(item) for item in selected],
    )


@router.delete("/{norad_id}/history")
def clear_tracking_history(norad_id: int) -> dict[str, Any]:
    if norad_id < 1:
        raise HTTPException(status_code=422, detail="Invalid NORAD ID.")

    with _HISTORY_LOCK:
        previous_count = len(_TRACK_HISTORY.get(norad_id, []))
        _TRACK_HISTORY.pop(norad_id, None)

    return {
        "norad_id": norad_id,
        "cleared": True,
        "previous_count": previous_count,
    }


__all__ = [
    "router",
    "TrackingState",
    "GroundTrackPoint",
    "GroundTrackSegment",
    "GroundTrackResponse",
    "TrackingHistoryResponse",
    "TrackingHealthResponse",
    "TrackingCatalogResponse",
    "teme_to_ecef",
    "ecef_to_geodetic",
    "build_ground_track",
    "_split_dateline",
    "_utc",
]