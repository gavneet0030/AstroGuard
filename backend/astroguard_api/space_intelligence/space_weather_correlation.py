from __future__ import annotations

import logging
import math

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import space_weather

logger = logging.getLogger(__name__)

router = APIRouter(tags=["space-weather-correlation"])

MAX_TEMPORAL_DISTANCE = timedelta(hours=3)


class SatelliteAnomalyEvent(BaseModel):
    norad_id: int | None = Field(default=None, ge=1, le=999999)
    event_type: str = Field(min_length=2, max_length=100)
    observed_at: datetime
    severity: int = Field(default=3, ge=1, le=5)
    description: str | None = Field(default=None, max_length=1000)
    telemetry: dict[str, Any] | None = None


def _normalise_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None

        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"

        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            return None
    else:
        return None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed.astimezone(timezone.utc)


def _finite_number(value: Any) -> float | None:
    if value is None or value == "":
        return None

    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if not math.isfinite(number):
        return None

    return number


def _nearest_record(
    records: list[dict[str, Any]],
    event_time: datetime,
) -> tuple[dict[str, Any] | None, float | None]:
    nearest: dict[str, Any] | None = None
    nearest_seconds: float | None = None

    for record in records:
        timestamp = _normalise_datetime(record.get("time_tag"))
        if timestamp is None:
            continue

        distance = abs((timestamp - event_time).total_seconds())

        if nearest_seconds is None or distance < nearest_seconds:
            nearest = record
            nearest_seconds = distance

    if nearest_seconds is None:
        return None, None

    if nearest_seconds > MAX_TEMPORAL_DISTANCE.total_seconds():
        return None, nearest_seconds

    return nearest, nearest_seconds


def _fetch_product(product: str) -> tuple[list[dict[str, Any]], str | None]:
    try:
        response = space_weather._feed_response(product, 500)
    except HTTPException as exc:
        detail = exc.detail
        if isinstance(detail, dict):
            message = str(detail.get("message", "Provider unavailable"))
        else:
            message = str(detail)
        return [], message
    except Exception as exc:
        logger.exception("Unexpected NOAA feed error for %s", product)
        return [], f"Unexpected provider error: {type(exc).__name__}"

    records = response.get("records", [])
    if not isinstance(records, list):
        return [], "Provider returned an invalid records collection"

    valid = [
        record
        for record in records
        if isinstance(record, dict)
    ]

    return valid, None


def _make_evidence(
    product: str,
    record: dict[str, Any],
    distance_seconds: float,
    metric: str,
    value: float,
    threshold: str,
    points: int,
    explanation: str,
) -> dict[str, Any]:
    return {
        "product": product,
        "observation_time": record.get("time_tag"),
        "distance_from_event_seconds": round(distance_seconds, 1),
        "metric": metric,
        "value": value,
        "threshold": threshold,
        "association_points": points,
        "explanation": explanation,
    }


def evaluate_correlation(
    event: SatelliteAnomalyEvent,
) -> dict[str, Any]:
    event_time = _normalise_datetime(event.observed_at)

    if event_time is None:
        raise ValueError("Invalid event timestamp")

    product_names = ("kp", "plasma", "mag")
    products: dict[str, list[dict[str, Any]]] = {}
    provider_errors: dict[str, str] = {}

    for product in product_names:
        records, error = _fetch_product(product)
        products[product] = records

        if error:
            provider_errors[product] = error

    evidence: list[dict[str, Any]] = []
    temporal_matches = 0
    temporal_quality: list[float] = []

    # Kp index: geomagnetic activity indicator.
    kp_record, kp_distance = _nearest_record(
        products["kp"], event_time
    )

    if kp_record is not None and kp_distance is not None:
        kp_value = _finite_number(kp_record.get("Kp"))

        if kp_value is not None:
            temporal_matches += 1
            temporal_quality.append(
                max(0.0, 1.0 - kp_distance / MAX_TEMPORAL_DISTANCE.total_seconds())
            )

            if kp_value >= 7:
                points = 35
                threshold = "Kp >= 7"
                explanation = "Strong geomagnetic activity near the event time."
            elif kp_value >= 5:
                points = 25
                threshold = "Kp >= 5"
                explanation = "Geomagnetic storm-level Kp observation near the event."
            elif kp_value >= 4:
                points = 12
                threshold = "Kp >= 4"
                explanation = "Elevated geomagnetic activity near the event."
            else:
                points = 0
                threshold = "Kp < 4"
                explanation = "No elevated Kp threshold was met."

            if points:
                evidence.append(
                    _make_evidence(
                        "kp",
                        kp_record,
                        kp_distance,
                        "Kp",
                        kp_value,
                        threshold,
                        points,
                        explanation,
                    )
                )

    # Solar-wind speed: high upstream flow can be relevant context.
    plasma_record, plasma_distance = _nearest_record(
        products["plasma"], event_time
    )

    if plasma_record is not None and plasma_distance is not None:
        speed = _finite_number(plasma_record.get("speed"))

        if speed is not None:
            temporal_matches += 1
            temporal_quality.append(
                max(
                    0.0,
                    1.0 - plasma_distance / MAX_TEMPORAL_DISTANCE.total_seconds(),
                )
            )

            if speed >= 700:
                points = 20
                threshold = "speed >= 700 km/s"
                explanation = "High solar-wind speed was observed near the event."
            elif speed >= 500:
                points = 10
                threshold = "speed >= 500 km/s"
                explanation = "Elevated solar-wind speed was observed near the event."
            else:
                points = 0
                threshold = "speed < 500 km/s"
                explanation = "No elevated solar-wind speed threshold was met."

            if points:
                evidence.append(
                    _make_evidence(
                        "plasma",
                        plasma_record,
                        plasma_distance,
                        "speed_km_s",
                        speed,
                        threshold,
                        points,
                        explanation,
                    )
                )

    # Southward Bz GSM: negative values can be relevant to coupling.
    mag_record, mag_distance = _nearest_record(
        products["mag"], event_time
    )

    if mag_record is not None and mag_distance is not None:
        bz = _finite_number(mag_record.get("bz_gsm"))

        if bz is not None:
            temporal_matches += 1
            temporal_quality.append(
                max(0.0, 1.0 - mag_distance / MAX_TEMPORAL_DISTANCE.total_seconds())
            )

            if bz <= -10:
                points = 30
                threshold = "Bz GSM <= -10 nT"
                explanation = "Strong southward Bz was observed near the event."
            elif bz <= -5:
                points = 20
                threshold = "Bz GSM <= -5 nT"
                explanation = "Southward Bz was observed near the event."
            elif bz < 0:
                points = 8
                threshold = "Bz GSM < 0 nT"
                explanation = "A southward Bz observation was present near the event."
            else:
                points = 0
                threshold = "Bz GSM >= 0 nT"
                explanation = "No southward Bz threshold was met."

            if points:
                evidence.append(
                    _make_evidence(
                        "mag",
                        mag_record,
                        mag_distance,
                        "bz_gsm_nt",
                        bz,
                        threshold,
                        points,
                        explanation,
                    )
                )

    raw_score = sum(
        item["association_points"]
        for item in evidence
    )
    association_score = min(100, max(0, raw_score))

    if temporal_matches == 0:
        confidence = 0.0
        status = "insufficient_data"
    else:
        coverage = temporal_matches / 3.0
        average_temporal_quality = (
            sum(temporal_quality) / len(temporal_quality)
            if temporal_quality
            else 0.0
        )
        confidence = round(
            coverage * (0.75 + 0.25 * average_temporal_quality),
            3,
        )
        status = "evaluated"

    if association_score >= 60:
        association_band = "strong"
    elif association_score >= 25:
        association_band = "moderate"
    else:
        association_band = "weak"

    if status == "insufficient_data":
        association_band = "not_assessable"

    return {
        "status": status,
        "event": {
            "norad_id": event.norad_id,
            "event_type": event.event_type,
            "observed_at": event_time.isoformat(),
            "severity": event.severity,
            "description": event.description,
        },
        "assessment": {
            "association_score": association_score,
            "association_band": association_band,
            "data_coverage": round(temporal_matches / 3.0, 3),
            "confidence": confidence,
            "matched_products": temporal_matches,
            "evaluated_products": 3,
            "temporal_window_hours": 3,
        },
        "evidence": evidence,
        "provider_errors": provider_errors,
        "methodology": {
            "kp_thresholds": {
                "elevated": 4,
                "storm_level": 5,
                "strong_activity": 7,
            },
            "solar_wind_speed_thresholds_km_s": [500, 700],
            "southward_bz_thresholds_nt": [-5, -10],
            "maximum_temporal_distance_hours": 3,
            "score_cap": 100,
        },
        "limitations": [
            "This score is a heuristic temporal-association indicator, not a validated probability.",
            "Temporal proximity does not establish physical causation.",
            "The engine does not calculate orbital decay, collision probability, radiation dose, or spacecraft failure probability.",
            "The NOAA feeds may have different sampling intervals and reporting latency.",
            "The engine uses the nearest available observation within a three-hour window.",
            "Missing feeds reduce data coverage and confidence.",
            "This evaluation is not an operational command or safety determination.",
        ],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health")
def correlation_health() -> dict[str, Any]:
    return {
        "status": "available",
        "engine": "AstroGuard Space-Weather Correlation",
        "version": "1.0",
        "temporal_window_hours": 3,
        "products": ["kp", "plasma", "mag"],
        "method": "bounded heuristic temporal association",
        "persistent_history": False,
    }


@router.post("/evaluate")
def correlate_satellite_anomaly(
    event: SatelliteAnomalyEvent,
) -> dict[str, Any]:
    try:
        return evaluate_correlation(event)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc