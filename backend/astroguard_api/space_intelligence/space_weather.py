from __future__ import annotations

import json
import logging
import math
import threading
import time
import urllib.error
import urllib.request

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query

logger = logging.getLogger(__name__)

router = APIRouter(tags=["space-weather"])

SOURCE = "NOAA Space Weather Prediction Center"
REQUEST_TIMEOUT_SECONDS = 12.0
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
CACHE_TTL_SECONDS = 180
CACHE_MAX_ENTRIES = 32

PRODUCT_URLS = {
    "kp": "https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json",
    "plasma": "https://services.swpc.noaa.gov/products/solar-wind/plasma-7-day.json",
    "mag": "https://services.swpc.noaa.gov/products/solar-wind/mag-7-day.json",
    "alerts": "https://services.swpc.noaa.gov/products/alerts.json",
}

_cache: dict[str, tuple[float, Any]] = {}
_cache_lock = threading.RLock()


class SpaceWeatherProviderError(RuntimeError):
    """Raised when a NOAA product cannot be retrieved or decoded."""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fetch_json(url: str) -> Any:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "AstroGuard-SpaceWeather/1.0",
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=REQUEST_TIMEOUT_SECONDS,
        ) as response:
            status = getattr(response, "status", 200)
            if status != 200:
                raise SpaceWeatherProviderError(
                    f"NOAA returned HTTP {status}"
                )

            body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                raise SpaceWeatherProviderError(
                    "NOAA response exceeded the configured size limit"
                )

        try:
            return json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SpaceWeatherProviderError(
                "NOAA returned invalid JSON"
            ) from exc

    except urllib.error.HTTPError as exc:
        raise SpaceWeatherProviderError(
            f"NOAA HTTP error: {exc.code}"
        ) from exc
    except urllib.error.URLError as exc:
        raise SpaceWeatherProviderError(
            f"NOAA network error: {exc.reason}"
        ) from exc
    except TimeoutError as exc:
        raise SpaceWeatherProviderError(
            "NOAA request timed out"
        ) from exc


def _cached_fetch(product: str) -> tuple[Any, bool]:
    if product not in PRODUCT_URLS:
        raise ValueError(f"Unsupported NOAA product: {product}")

    now = time.monotonic()

    with _cache_lock:
        cached = _cache.get(product)
        if cached and now - cached[0] < CACHE_TTL_SECONDS:
            return cached[1], True

    try:
        payload = _fetch_json(PRODUCT_URLS[product])
    except SpaceWeatherProviderError:
        with _cache_lock:
            stale = _cache.get(product)
        if stale:
            return stale[1], True
        raise

    with _cache_lock:
        if len(_cache) >= CACHE_MAX_ENTRIES and product not in _cache:
            oldest_key = min(_cache, key=lambda key: _cache[key][0])
            _cache.pop(oldest_key, None)

        _cache[product] = (time.monotonic(), payload)

    return payload, False


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _safe_number(value: Any) -> float | None:
    if value is None or value == "":
        return None

    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if not math.isfinite(result):
        return None

    return result


def _table_to_records(payload: Any) -> list[dict[str, Any]]:
    """
    Convert NOAA's header-row JSON tables into dictionaries.
    Invalid rows and malformed headers are ignored safely.
    """
    if not isinstance(payload, list) or len(payload) < 2:
        return []

    header = payload[0]
    if not isinstance(header, list):
        return []

    names = [
        str(name).strip()
        for name in header
        if name is not None
    ]

    if not names or len(names) != len(header):
        return []

    records: list[dict[str, Any]] = []

    for row in payload[1:]:
        if not isinstance(row, list) or len(row) != len(names):
            continue

        record = {
            names[index]: value
            for index, value in enumerate(row)
        }

        if not any(value is not None and value != "" for value in row):
            continue

        records.append(record)

    return records


def _object_feed_to_records(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, list):
        return []

    records: list[dict[str, Any]] = []

    for item in payload:
        if not isinstance(item, dict):
            continue
        if not any(value is not None and value != "" for value in item.values()):
            continue
        records.append(dict(item))

    return records


def _normalise_feed(payload: Any) -> list[dict[str, Any]]:
    table_records = _table_to_records(payload)
    if table_records:
        return table_records
    return _object_feed_to_records(payload)


def _normalise_alerts(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, list):
        return []

    result: list[dict[str, Any]] = []

    for item in payload:
        if not isinstance(item, dict):
            continue

        result.append({
            "product_id": item.get("product_id"),
            "issue_datetime": item.get("issue_datetime"),
            "message": item.get("message"),
            "message_type": item.get("message_type"),
            "serial_number": item.get("serial_number"),
        })

    return result


def _bounded_limit(value: int) -> int:
    return max(1, min(int(value), 500))


def _feed_response(
    product: str,
    limit: int,
) -> dict[str, Any]:
    try:
        payload, cached = _cached_fetch(product)
    except (SpaceWeatherProviderError, ValueError) as exc:
        logger.warning("NOAA product %s unavailable: %s", product, exc)
        raise HTTPException(
            status_code=502,
            detail={
                "error": "space_weather_provider_unavailable",
                "provider": SOURCE,
                "product": product,
                "message": str(exc),
            },
        ) from exc

    if product == "alerts":
        records = _normalise_alerts(payload)
    else:
        records = _normalise_feed(payload)

    records = records[-_bounded_limit(limit):]

    return {
        "source": SOURCE,
        "product": product,
        "fetched_at": utc_now_iso(),
        "cached": cached,
        "record_count": len(records),
        "records": records,
    }


def _latest_numeric(
    record: dict[str, Any] | None,
    key: str,
) -> float | None:
    if not record:
        return None
    return _safe_number(record.get(key))


@router.get("/health")
def weather_health() -> dict[str, Any]:
    with _cache_lock:
        cached_products = sorted(_cache.keys())

    return {
        "status": "available",
        "provider": SOURCE,
        "products": sorted(PRODUCT_URLS.keys()),
        "cached_products": cached_products,
        "cache_ttl_seconds": CACHE_TTL_SECONDS,
        "request_timeout_seconds": REQUEST_TIMEOUT_SECONDS,
    }


@router.get("/kp")
def planetary_k_index(
    limit: int = Query(default=48, ge=1, le=500),
) -> dict[str, Any]:
    return _feed_response("kp", limit)


@router.get("/solar-wind")
def solar_wind(
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    plasma = _feed_response("plasma", limit)
    magnetic = _feed_response("mag", limit)

    return {
        "source": SOURCE,
        "fetched_at": utc_now_iso(),
        "plasma": plasma,
        "magnetic_field": magnetic,
    }


@router.get("/alerts")
def space_weather_alerts(
    limit: int = Query(default=50, ge=1, le=500),
) -> dict[str, Any]:
    return _feed_response("alerts", limit)


@router.get("/summary")
def space_weather_summary() -> dict[str, Any]:
    """
    Partial-result summary: one failed NOAA feed does not hide
    successful feeds. Values are observations, not forecasts.
    """
    products: dict[str, Any] = {}
    errors: dict[str, str] = {}

    for product in ("kp", "plasma", "mag", "alerts"):
        try:
            products[product] = _feed_response(product, 10)
        except HTTPException as exc:
            detail = exc.detail
            errors[product] = (
                detail.get("message", "Provider unavailable")
                if isinstance(detail, dict)
                else str(detail)
            )

    kp_records = products.get("kp", {}).get("records", [])
    plasma_records = products.get("plasma", {}).get("records", [])
    mag_records = products.get("mag", {}).get("records", [])
    alert_records = products.get("alerts", {}).get("records", [])

    latest_kp = kp_records[-1] if kp_records else None
    latest_plasma = plasma_records[-1] if plasma_records else None
    latest_mag = mag_records[-1] if mag_records else None

    return {
        "source": SOURCE,
        "generated_at": utc_now_iso(),
        "status": "partial" if errors else "available",
        "observations": {
            "kp": {
                "time_tag": latest_kp.get("time_tag") if latest_kp else None,
                "value": _latest_numeric(latest_kp, "Kp"),
            },
            "solar_wind": {
                "time_tag": (
                    latest_plasma.get("time_tag")
                    if latest_plasma else None
                ),
                "speed_km_s": _latest_numeric(
                    latest_plasma, "speed"
                ),
                "density_cm3": _latest_numeric(
                    latest_plasma, "density"
                ),
                "temperature_k": _latest_numeric(
                    latest_plasma, "temperature"
                ),
            },
            "magnetic_field": {
                "time_tag": latest_mag.get("time_tag") if latest_mag else None,
                "bt_nt": _latest_numeric(latest_mag, "bt"),
                "bz_gsm_nt": _latest_numeric(latest_mag, "bz_gsm"),
            },
            "recent_alert_count": len(alert_records),
        },
        "products": products,
        "errors": errors,
        "interpretation_note": (
            "NOAA observations are informational. They are not a "
            "satellite collision probability or operational forecast."
        ),
    }