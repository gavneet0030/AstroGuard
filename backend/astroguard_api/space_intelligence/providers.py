from __future__ import annotations
import json
import time
import urllib.request
from typing import Any
from .config import (
    CELESTRAK_URL, CELESTRAK_STATIONS_URL, NOAA_KP_URL, HTTP_TIMEOUT,
    CATALOG_TTL_SECONDS, MAX_CATALOG_RECORDS, USER_AGENT
)

_catalog_cache: dict[str, Any] = {
    "fetched_at": 0.0,
    "records": [],
    "source": "CelesTrak",
}

def _fetch_text(url: str) -> str:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"}
    )
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
                if response.status != 200:
                    raise RuntimeError(
                        f"External provider returned HTTP {response.status}"
                    )
                return response.read().decode("utf-8", errors="replace")
        except Exception as exc:
            last_error = exc
            if attempt == 0:
                time.sleep(0.25)
    if last_error is not None:
        raise RuntimeError(f"External provider request failed: {last_error}") from last_error
    raise RuntimeError("External provider request failed")

def parse_tle_catalog(text: str) -> list[dict]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    records = []
    index = 0
    while index + 2 < len(lines):
        name, line1, line2 = lines[index:index + 3]
        if line1.startswith("1 ") and line2.startswith("2 "):
            try:
                norad_id = int(line1[2:7])
                records.append({
                    "name": name.removeprefix("0 "),
                    "norad_id": norad_id,
                    "line1": line1,
                    "line2": line2,
                    "source": "CelesTrak",
                })
                index += 3
                continue
            except (ValueError, IndexError):
                pass
        index += 1
    return records[:MAX_CATALOG_RECORDS]

def get_satellite_catalog(force_refresh: bool = False) -> dict:
    now = time.time()
    if (
        not force_refresh
        and _catalog_cache["records"]
        and now - _catalog_cache["fetched_at"] < CATALOG_TTL_SECONDS
    ):
        return {
            "records": _catalog_cache["records"],
            "source": _catalog_cache["source"],
            "cached": True,
            "fetched_at": _catalog_cache["fetched_at"],
        }

    active_error: RuntimeError | None = None
    try:
        records = parse_tle_catalog(_fetch_text(CELESTRAK_URL))
    except RuntimeError as exc:
        active_error = exc
        records = []

    source = "CelesTrak"
    if not records:
        if active_error is None:
            active_error = RuntimeError(
                "CelesTrak active response contained no valid TLE records"
            )
        try:
            records = parse_tle_catalog(_fetch_text(CELESTRAK_STATIONS_URL))
        except RuntimeError as fallback_error:
            raise RuntimeError(
                "CelesTrak active catalogue failed and the stations fallback "
                f"also failed: {fallback_error}"
            ) from active_error
        if not records:
            raise RuntimeError(
                "CelesTrak active catalogue and stations fallback contained "
                "no valid TLE records"
            ) from active_error
        source = "CelesTrak stations fallback"
        records = [dict(record, source=source) for record in records]

    _catalog_cache.update(
        {"fetched_at": now, "records": records, "source": source}
    )
    return {
        "records": records,
        "source": source,
        "cached": False,
        "fetched_at": now,
    }

def get_satellite(norad_id: int) -> dict:
    catalog = get_satellite_catalog()
    for item in catalog["records"]:
        if item["norad_id"] == norad_id:
            return item
    raise KeyError(f"Satellite NORAD ID {norad_id} not found in current catalog")

def get_space_weather() -> dict:
    raw = json.loads(_fetch_text(NOAA_KP_URL))
    if not isinstance(raw, list) or not raw:
        raise RuntimeError("Unexpected NOAA Kp response")
    values = []

    if isinstance(raw[0], dict):
        values = [item for item in raw if isinstance(item, dict)]
    else:
        if len(raw) < 2:
            raise RuntimeError("Unexpected NOAA Kp response")
        headers = raw[0]
        if not isinstance(headers, list):
            raise RuntimeError("Unexpected NOAA Kp header format")
        for row in raw[1:]:
            if not isinstance(row, list) or len(row) != len(headers):
                continue
            values.append(dict(zip(headers, row)))
    return {
        "source": "NOAA SWPC",
        "fetched_at": time.time(),
        "records": values[-48:],
        "record_count": len(values),
    }