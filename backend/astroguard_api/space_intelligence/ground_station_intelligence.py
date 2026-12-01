from __future__ import annotations

from contextlib import closing

import math
import os
import re
import sqlite3
import uuid

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from sgp4.api import Satrec, jday

from .providers import get_satellite_catalog


router = APIRouter(tags=["Space Intelligence — Ground Stations"])

_WGS84_A_KM = 6378.137
_WGS84_F = 1.0 / 298.257223563
_WGS84_E2 = _WGS84_F * (2.0 - _WGS84_F)
_EARTH_ROTATION_RAD_PER_SEC = 7.29211514670698e-5

_MAX_PREDICTION_HOURS = 24.0
_MIN_STEP_SECONDS = 10
_MAX_STEP_SECONDS = 300
_DEFAULT_STEP_SECONDS = 60
_CROSSING_REFINEMENT_SECONDS = 1.0


# ---------------------------------------------------------------------
# API schemas
# ---------------------------------------------------------------------

class GroundStationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    latitude: float
    longitude: float
    altitude_m: float = Field(default=0.0, ge=-500.0, le=10000.0)
    minimum_elevation_deg: float = Field(default=10.0, ge=0.0, le=89.0)
    description: str = Field(default="", max_length=1000)


class GroundStationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    latitude: float | None = None
    longitude: float | None = None
    altitude_m: float | None = Field(default=None, ge=-500.0, le=10000.0)
    minimum_elevation_deg: float | None = Field(default=None, ge=0.0, le=89.0)
    description: str | None = Field(default=None, max_length=1000)


class GroundStationRecord(BaseModel):
    station_id: str
    name: str
    latitude: float
    longitude: float
    altitude_m: float
    minimum_elevation_deg: float
    description: str
    created_at: str
    updated_at: str


# ---------------------------------------------------------------------
# Validation and persistence
# ---------------------------------------------------------------------

def _validate_coordinates(latitude: float, longitude: float) -> None:
    if not math.isfinite(latitude) or not -90.0 <= latitude <= 90.0:
        raise ValueError("Latitude must be between -90 and 90 degrees.")

    if not math.isfinite(longitude) or not -180.0 <= longitude <= 180.0:
        raise ValueError("Longitude must be between -180 and 180 degrees.")


def _validate_station_values(values: dict[str, Any]) -> None:
    if "latitude" in values and values["latitude"] is not None:
        if not math.isfinite(float(values["latitude"])):
            raise ValueError("Latitude must be finite.")

    if "longitude" in values and values["longitude"] is not None:
        if not math.isfinite(float(values["longitude"])):
            raise ValueError("Longitude must be finite.")

    latitude = values.get("latitude")
    longitude = values.get("longitude")

    if latitude is not None and longitude is not None:
        _validate_coordinates(float(latitude), float(longitude))

    if "minimum_elevation_deg" in values:
        elevation = float(values["minimum_elevation_deg"])
        if not math.isfinite(elevation) or not 0.0 <= elevation <= 89.0:
            raise ValueError("Minimum elevation must be between 0 and 89 degrees.")

    if "altitude_m" in values:
        altitude = float(values["altitude_m"])
        if not math.isfinite(altitude) or not -500.0 <= altitude <= 10000.0:
            raise ValueError("Altitude must be between -500 and 10000 metres.")


def _database_path() -> Path:
    configured = os.environ.get("ASTROGUARD_GROUND_STATION_DB")

    if configured:
        return Path(configured).expanduser().resolve()

    # This module is located at:
    # backend/astroguard_api/space_intelligence/
    repository_root = Path(__file__).resolve().parents[3]

    return (
        repository_root
        / "backend"
        / "data"
        / "space_intelligence"
        / "ground_stations.sqlite3"
    )


def _connect() -> sqlite3.Connection:
    path = _database_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        str(path),
        timeout=15.0,
        isolation_level="DEFERRED",
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 15000")

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS ground_stations (
            station_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            altitude_m REAL NOT NULL DEFAULT 0,
            minimum_elevation_deg REAL NOT NULL DEFAULT 10,
            description TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            CHECK(latitude >= -90 AND latitude <= 90),
            CHECK(longitude >= -180 AND longitude <= 180),
            CHECK(altitude_m >= -500 AND altitude_m <= 10000),
            CHECK(minimum_elevation_deg >= 0 AND minimum_elevation_deg <= 89)
        )
        """
    )

    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_ground_stations_name
        ON ground_stations(name)
        """
    )

    connection.commit()
    return connection


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "station_id": row["station_id"],
        "name": row["name"],
        "latitude": float(row["latitude"]),
        "longitude": float(row["longitude"]),
        "altitude_m": float(row["altitude_m"]),
        "minimum_elevation_deg": float(row["minimum_elevation_deg"]),
        "description": row["description"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_ground_stations() -> list[dict[str, Any]]:
    with closing(_connect()) as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM ground_stations
            ORDER BY name COLLATE NOCASE ASC
            """
        ).fetchall()

    return [_row_to_dict(row) for row in rows]


def get_ground_station(station_id: str) -> dict[str, Any] | None:
    with closing(_connect()) as connection:
        row = connection.execute(
            "SELECT * FROM ground_stations WHERE station_id = ?",
            (station_id,),
        ).fetchone()

    return _row_to_dict(row) if row else None


def create_ground_station(payload: dict[str, Any]) -> dict[str, Any]:
    _validate_station_values(payload)
    _validate_coordinates(
        float(payload["latitude"]),
        float(payload["longitude"]),
    )

    station_name = str(payload["name"]).strip()
    if len(station_name) < 2:
        raise ValueError("Station name must contain at least two characters.")

    slug = re.sub(r"[^a-z0-9]+", "-", station_name.lower()).strip("-")
    station_id = f"{slug[:40] or 'station'}-{uuid.uuid4().hex[:8]}"

    now = datetime.now(timezone.utc).isoformat()

    values = {
        "station_id": station_id,
        "name": station_name,
        "latitude": float(payload["latitude"]),
        "longitude": float(payload["longitude"]),
        "altitude_m": float(payload.get("altitude_m", 0.0)),
        "minimum_elevation_deg": float(
            payload.get("minimum_elevation_deg", 10.0)
        ),
        "description": str(payload.get("description", "")).strip(),
        "created_at": now,
        "updated_at": now,
    }

    with closing(_connect()) as connection:
        connection.execute(
            """
            INSERT INTO ground_stations (
                station_id, name, latitude, longitude, altitude_m,
                minimum_elevation_deg, description, created_at, updated_at
            )
            VALUES (
                :station_id, :name, :latitude, :longitude, :altitude_m,
                :minimum_elevation_deg, :description, :created_at, :updated_at
            )
            """,
            values,
        )
        connection.commit()

    return values


def update_ground_station(
    station_id: str,
    updates: dict[str, Any],
) -> dict[str, Any] | None:
    current = get_ground_station(station_id)

    if current is None:
        return None

    allowed = {
        "name",
        "latitude",
        "longitude",
        "altitude_m",
        "minimum_elevation_deg",
        "description",
    }

    values = {
        key: value
        for key, value in updates.items()
        if key in allowed and value is not None
    }

    if not values:
        return current

    merged = dict(current)
    merged.update(values)
    _validate_station_values(merged)
    _validate_coordinates(
        float(merged["latitude"]),
        float(merged["longitude"]),
    )

    if "name" in values:
        merged["name"] = str(merged["name"]).strip()
        if len(merged["name"]) < 2:
            raise ValueError("Station name must contain at least two characters.")

    if "description" in values:
        merged["description"] = str(merged["description"]).strip()

    now = datetime.now(timezone.utc).isoformat()

    with closing(_connect()) as connection:
        connection.execute(
            """
            UPDATE ground_stations
            SET name = ?,
                latitude = ?,
                longitude = ?,
                altitude_m = ?,
                minimum_elevation_deg = ?,
                description = ?,
                updated_at = ?
            WHERE station_id = ?
            """,
            (
                merged["name"],
                float(merged["latitude"]),
                float(merged["longitude"]),
                float(merged["altitude_m"]),
                float(merged["minimum_elevation_deg"]),
                merged["description"],
                now,
                station_id,
            ),
        )
        connection.commit()

    return get_ground_station(station_id)


def delete_ground_station(station_id: str) -> bool:
    with closing(_connect()) as connection:
        cursor = connection.execute(
            "DELETE FROM ground_stations WHERE station_id = ?",
            (station_id,),
        )
        connection.commit()

    return cursor.rowcount > 0


# ---------------------------------------------------------------------
# Orbital coordinate utilities
# ---------------------------------------------------------------------

def _normalise_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def _julian_date(value: datetime) -> tuple[float, float]:
    current = _normalise_utc(value)

    seconds = (
        current.second
        + current.microsecond / 1_000_000.0
    )

    return jday(
        current.year,
        current.month,
        current.day,
        current.hour,
        current.minute,
        seconds,
    )


def _gmst_radians(julian_date: float, fraction: float) -> float:
    jd = julian_date + fraction
    t = (jd - 2451545.0) / 36525.0

    degrees = (
        280.46061837
        + 360.98564736629 * (jd - 2451545.0)
        + 0.000387933 * t * t
        - (t * t * t) / 38710000.0
    )

    return math.radians(degrees % 360.0)


def _teme_to_ecef(
    position_teme_km: tuple[float, float, float],
    timestamp: datetime,
) -> tuple[float, float, float]:
    jd, fraction = _julian_date(timestamp)
    theta = _gmst_radians(jd, fraction)

    x_teme, y_teme, z_teme = position_teme_km

    cosine = math.cos(theta)
    sine = math.sin(theta)

    x_ecef = cosine * x_teme + sine * y_teme
    y_ecef = -sine * x_teme + cosine * y_teme
    z_ecef = z_teme

    return x_ecef, y_ecef, z_ecef


def _station_ecef_km(
    latitude_deg: float,
    longitude_deg: float,
    altitude_m: float,
) -> tuple[float, float, float]:
    _validate_coordinates(latitude_deg, longitude_deg)

    latitude = math.radians(latitude_deg)
    longitude = math.radians(longitude_deg)
    altitude_km = altitude_m / 1000.0

    sin_latitude = math.sin(latitude)
    cos_latitude = math.cos(latitude)

    normal_radius = _WGS84_A_KM / math.sqrt(
        1.0 - _WGS84_E2 * sin_latitude * sin_latitude
    )

    x = (normal_radius + altitude_km) * cos_latitude * math.cos(longitude)
    y = (normal_radius + altitude_km) * cos_latitude * math.sin(longitude)
    z = (
        normal_radius * (1.0 - _WGS84_E2) + altitude_km
    ) * sin_latitude

    return x, y, z


def _look_angles(
    satellite_ecef_km: tuple[float, float, float],
    station: dict[str, Any],
) -> dict[str, float]:
    latitude_deg = float(station["latitude"])
    longitude_deg = float(station["longitude"])

    station_x, station_y, station_z = _station_ecef_km(
        latitude_deg,
        longitude_deg,
        float(station.get("altitude_m", 0.0)),
    )

    dx = satellite_ecef_km[0] - station_x
    dy = satellite_ecef_km[1] - station_y
    dz = satellite_ecef_km[2] - station_z

    latitude = math.radians(latitude_deg)
    longitude = math.radians(longitude_deg)

    sin_lat = math.sin(latitude)
    cos_lat = math.cos(latitude)
    sin_lon = math.sin(longitude)
    cos_lon = math.cos(longitude)

    east = -sin_lon * dx + cos_lon * dy

    north = (
        -sin_lat * cos_lon * dx
        - sin_lat * sin_lon * dy
        + cos_lat * dz
    )

    up = (
        cos_lat * cos_lon * dx
        + cos_lat * sin_lon * dy
        + sin_lat * dz
    )

    horizontal_range = math.hypot(east, north)
    slant_range = math.sqrt(east * east + north * north + up * up)

    azimuth = math.degrees(math.atan2(east, north)) % 360.0
    elevation = math.degrees(math.atan2(up, horizontal_range))

    return {
        "azimuth_deg": azimuth,
        "elevation_deg": elevation,
        "range_km": slant_range,
    }


def _satellite_state(
    satellite: Satrec,
    timestamp: datetime,
) -> dict[str, Any]:
    jd, fraction = _julian_date(timestamp)

    error_code, position, velocity = satellite.sgp4(jd, fraction)

    if error_code != 0:
        raise ValueError(
            f"SGP4 propagation failed with error code {error_code}."
        )

    position_teme = (
        float(position[0]),
        float(position[1]),
        float(position[2]),
    )

    velocity_teme = (
        float(velocity[0]),
        float(velocity[1]),
        float(velocity[2]),
    )

    ecef = _teme_to_ecef(position_teme, timestamp)

    return {
        "position_teme_km": position_teme,
        "velocity_teme_km_s": velocity_teme,
        "position_ecef_km": ecef,
    }


# ---------------------------------------------------------------------
# Pass prediction with crossing-time refinement
# ---------------------------------------------------------------------

def _evaluate_elevation(
    satellite: Satrec,
    station: dict[str, Any],
    timestamp: datetime,
) -> dict[str, Any]:
    state = _satellite_state(satellite, timestamp)
    angles = _look_angles(state["position_ecef_km"], station)

    return {
        "timestamp": _normalise_utc(timestamp).isoformat(),
        "azimuth_deg": angles["azimuth_deg"],
        "elevation_deg": angles["elevation_deg"],
        "range_km": angles["range_km"],
    }


def _refine_crossing(
    satellite: Satrec,
    station: dict[str, Any],
    left_time: datetime,
    right_time: datetime,
    threshold_deg: float,
    rising: bool,
) -> datetime:
    left = _normalise_utc(left_time)
    right = _normalise_utc(right_time)

    while (right - left).total_seconds() > _CROSSING_REFINEMENT_SECONDS:
        midpoint = left + (right - left) / 2
        elevation = _evaluate_elevation(
            satellite,
            station,
            midpoint,
        )["elevation_deg"]

        is_visible = elevation >= threshold_deg

        if rising:
            if is_visible:
                right = midpoint
            else:
                left = midpoint
        else:
            if is_visible:
                left = midpoint
            else:
                right = midpoint

    return right if rising else left


def predict_station_passes(
    line1: str,
    line2: str,
    station: dict[str, Any],
    start_time: datetime | None = None,
    hours: float = 12.0,
    minimum_elevation_deg: float | None = None,
    step_seconds: int = _DEFAULT_STEP_SECONDS,
) -> dict[str, Any]:
    if not line1.startswith("1 ") or not line2.startswith("2 "):
        raise ValueError("Invalid TLE lines.")

    if not math.isfinite(hours) or not 0.0 < hours <= _MAX_PREDICTION_HOURS:
        raise ValueError(
            f"Prediction horizon must be greater than zero and at most "
            f"{_MAX_PREDICTION_HOURS} hours."
        )

    if not _MIN_STEP_SECONDS <= int(step_seconds) <= _MAX_STEP_SECONDS:
        raise ValueError(
            f"Step must be between {_MIN_STEP_SECONDS} and "
            f"{_MAX_STEP_SECONDS} seconds."
        )

    _validate_coordinates(
        float(station["latitude"]),
        float(station["longitude"]),
    )

    threshold = (
        float(minimum_elevation_deg)
        if minimum_elevation_deg is not None
        else float(station.get("minimum_elevation_deg", 10.0))
    )

    if not math.isfinite(threshold) or not 0.0 <= threshold <= 89.0:
        raise ValueError("Minimum elevation must be between 0 and 89 degrees.")

    start = _normalise_utc(
        start_time or datetime.now(timezone.utc)
    )
    end = start + timedelta(hours=hours)

    satellite = Satrec.twoline2rv(line1.strip(), line2.strip())

    samples: list[dict[str, Any]] = []
    current = start

    while current <= end:
        sample = _evaluate_elevation(
            satellite,
            station,
            current,
        )
        sample["_time"] = current
        samples.append(sample)
        current += timedelta(seconds=step_seconds)

    if samples[-1]["_time"] < end:
        final_sample = _evaluate_elevation(
            satellite,
            station,
            end,
        )
        final_sample["_time"] = end
        samples.append(final_sample)

    passes: list[dict[str, Any]] = []
    active_indices: list[int] = []

    def finish_pass(indices: list[int], rise: datetime, setting: datetime) -> None:
        if not indices:
            return

        peak = max(
            (samples[index] for index in indices),
            key=lambda item: item["elevation_deg"],
        )

        passes.append(
            {
                "aos": rise.isoformat(),
                "los": setting.isoformat(),
                "duration_seconds": max(
                    0.0,
                    (setting - rise).total_seconds(),
                ),
                "maximum_elevation_deg": peak["elevation_deg"],
                "maximum_elevation_at": peak["timestamp"],
                "maximum_elevation_azimuth_deg": peak["azimuth_deg"],
                "maximum_elevation_range_km": peak["range_km"],
                "minimum_elevation_deg": threshold,
            }
        )

    visible = (
        samples[0]["elevation_deg"] >= threshold
    )

    rise_time = start if visible else None

    if visible:
        active_indices.append(0)

    for index in range(1, len(samples)):
        previous = samples[index - 1]
        current_sample = samples[index]

        previous_visible = previous["elevation_deg"] >= threshold
        current_visible = current_sample["elevation_deg"] >= threshold

        if not previous_visible and current_visible:
            rise_time = _refine_crossing(
                satellite,
                station,
                previous["_time"],
                current_sample["_time"],
                threshold,
                rising=True,
            )
            active_indices = [index]

        elif previous_visible and current_visible:
            if rise_time is not None:
                active_indices.append(index)

        elif previous_visible and not current_visible:
            set_time = _refine_crossing(
                satellite,
                station,
                previous["_time"],
                current_sample["_time"],
                threshold,
                rising=False,
            )

            if rise_time is not None:
                finish_pass(active_indices, rise_time, set_time)

            rise_time = None
            active_indices = []

    if rise_time is not None and active_indices:
        finish_pass(active_indices, rise_time, end)

    # Internal datetime objects are not part of the API contract.
    for sample in samples:
        sample.pop("_time", None)

    return {
        "station": {
            "station_id": station.get("station_id"),
            "name": station.get("name"),
            "latitude": float(station["latitude"]),
            "longitude": float(station["longitude"]),
        },
        "prediction": {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "horizon_hours": hours,
            "sample_step_seconds": int(step_seconds),
            "crossing_refinement_seconds": _CROSSING_REFINEMENT_SECONDS,
            "minimum_elevation_deg": threshold,
            "method": "SGP4 + TEME/GMST approximate ECEF + WGS84 topocentric look angles",
            "frame_note": (
                "TEME-to-ECEF conversion uses GMST rotation. "
                "This is an operational approximation, not a precision "
                "IAU Earth-orientation transformation."
            ),
        },
        "pass_count": len(passes),
        "passes": passes,
    }


# ---------------------------------------------------------------------
# TLE catalogue lookup
# ---------------------------------------------------------------------

def _catalog_records(catalog: Any) -> list[dict[str, Any]]:
    if isinstance(catalog, dict):
        records = catalog.get("records")
        if records is None:
            records = catalog.get("items")
    else:
        records = getattr(catalog, "records", None)

    if not isinstance(records, list):
        return []

    return [
        record
        for record in records
        if isinstance(record, dict)
    ]


def _find_satellite_tle(norad_id: int) -> dict[str, str]:
    try:
        catalog = get_satellite_catalog()
    except TypeError:
        # Compatibility fallback for provider versions requiring a limit.
        catalog = get_satellite_catalog(limit=1000)

    for record in _catalog_records(catalog):
        try:
            candidate_id = int(record.get("norad_id"))
        except (TypeError, ValueError):
            continue

        if candidate_id != norad_id:
            continue

        line1 = str(record.get("line1", "")).strip()
        line2 = str(record.get("line2", "")).strip()

        if not line1.startswith("1 ") or not line2.startswith("2 "):
            raise ValueError("Satellite catalogue returned malformed TLE lines.")

        return {
            "name": str(record.get("name", f"NORAD {norad_id}")),
            "line1": line1,
            "line2": line2,
        }

    raise LookupError(
        f"NORAD ID {norad_id} was not found in the current satellite catalogue."
    )


# ---------------------------------------------------------------------
# API routes
# ---------------------------------------------------------------------

@router.get("/ground-stations")
def api_list_ground_stations():
    return {
        "count": len(list_ground_stations()),
        "items": list_ground_stations(),
    }


@router.post("/ground-stations", status_code=201)
def api_create_ground_station(payload: GroundStationCreate):
    try:
        station = create_ground_station(
            payload.model_dump()
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return station


@router.get("/ground-stations/{station_id}")
def api_get_ground_station(station_id: str):
    station = get_ground_station(station_id)

    if station is None:
        raise HTTPException(
            status_code=404,
            detail="Ground station not found.",
        )

    return station


@router.patch("/ground-stations/{station_id}")
def api_update_ground_station(
    station_id: str,
    payload: GroundStationUpdate,
):
    try:
        station = update_ground_station(
            station_id,
            payload.model_dump(exclude_unset=True),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if station is None:
        raise HTTPException(
            status_code=404,
            detail="Ground station not found.",
        )

    return station


@router.delete("/ground-stations/{station_id}", status_code=204)
def api_delete_ground_station(station_id: str):
    deleted = delete_ground_station(station_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Ground station not found.",
        )

    return None


@router.get("/ground-stations/{station_id}/passes/{norad_id}")
def api_predict_station_passes(
    station_id: str,
    norad_id: int,
    hours: float = Query(default=12.0, gt=0.0, le=24.0),
    step_seconds: int = Query(default=60, ge=10, le=300),
    minimum_elevation_deg: float | None = Query(
        default=None,
        ge=0.0,
        le=89.0,
    ),
    start_time: datetime | None = None,
):
    station = get_ground_station(station_id)

    if station is None:
        raise HTTPException(
            status_code=404,
            detail="Ground station not found.",
        )

    try:
        tle = _find_satellite_tle(norad_id)

        result = predict_station_passes(
            line1=tle["line1"],
            line2=tle["line2"],
            station=station,
            start_time=start_time,
            hours=hours,
            minimum_elevation_deg=minimum_elevation_deg,
            step_seconds=step_seconds,
        )

        result["satellite"] = {
            "norad_id": norad_id,
            "name": tle["name"],
        }

        return result

    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Pass prediction failed: {type(exc).__name__}",
        ) from exc
