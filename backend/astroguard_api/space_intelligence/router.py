from __future__ import annotations
import csv
import io
from datetime import datetime
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from . import providers, orbital, store
from .schemas import MissionCreate, MissionUpdate, PassRequest

router = APIRouter(prefix="/api/v1/space", tags=["Space Intelligence"])

@router.on_event("startup")
def _phase8_startup():
    store.initialize()

@router.get("/health")
def space_health():
    return {
        "service": "space-intelligence",
        "status": "available",
        "sgp4_available": orbital.SGP4_AVAILABLE,
        "mission_store": "sqlite",
    }

@router.get("/satellites")
def satellites(
    limit: int = Query(default=100, ge=1, le=5000),
    refresh: bool = False,
):
    try:
        result = providers.get_satellite_catalog(force_refresh=refresh)
        return {
            "source": result["source"],
            "cached": result["cached"],
            "fetched_at": result["fetched_at"],
            "total": len(result["records"]),
            "items": result["records"][:limit],
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Satellite provider unavailable: {exc}")

@router.get("/satellites/{norad_id}")
def satellite_detail(norad_id: int):
    try:
        return providers.get_satellite(norad_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

@router.get("/satellites/{norad_id}/position")
def satellite_position(norad_id: int, at: datetime | None = None):
    try:
        item = providers.get_satellite(norad_id)
        result = orbital.propagate_tle(item["line1"], item["line2"], at)
        return {"satellite": item, "position": result}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

@router.post("/passes/{norad_id}")
def satellite_passes(norad_id: int, request: PassRequest):
    try:
        item = providers.get_satellite(norad_id)
        passes = orbital.predict_passes(
            item["line1"], item["line2"],
            request.latitude, request.longitude, request.altitude_m,
            request.hours, request.minimum_elevation_deg, request.step_seconds,
        )
        return {
            "satellite": item,
            "observer": {
                "latitude": request.latitude,
                "longitude": request.longitude,
                "altitude_m": request.altitude_m,
            },
            "passes": passes,
            "count": len(passes),
        }
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

@router.get("/weather")
def space_weather():
    try:
        return providers.get_space_weather()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"NOAA provider unavailable: {exc}")

@router.get("/missions")
def missions():
    return {"items": store.list_missions()}

@router.post("/missions", status_code=201)
def create_mission(request: MissionCreate):
    data = request.model_dump(mode="json")
    if data.get("start_time") and data.get("end_time"):
        if data["end_time"] <= data["start_time"]:
            raise HTTPException(status_code=422, detail="end_time must be after start_time")
    return store.create_mission(data)

@router.get("/missions/{mission_id}")
def mission_detail(mission_id: int):
    item = store.get_mission(mission_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Mission not found")
    return item

@router.patch("/missions/{mission_id}")
def patch_mission(mission_id: int, request: MissionUpdate):
    item = store.update_mission(mission_id, request.model_dump(exclude_unset=True))
    if item is None:
        raise HTTPException(status_code=404, detail="Mission not found")
    return item

@router.delete("/missions/{mission_id}", status_code=204)
def remove_mission(mission_id: int):
    if not store.delete_mission(mission_id):
        raise HTTPException(status_code=404, detail="Mission not found")
    return None

@router.get("/reports/missions.csv")
def mission_report():
    from .phase8_7_10 import mission_csv_report_v2
    return mission_csv_report_v2()

# AstroGuard Phase 8.2 Ã¢â‚¬â€ Ground Station Intelligence
from .ground_station_intelligence import router as ground_station_intelligence_router

router.include_router(ground_station_intelligence_router)
# ASTROGUARD_PHASE8_3_TRACKING_ROUTER
from .tracking import router as satellite_tracking_router
router.include_router(satellite_tracking_router)

# Phase 8 Part 3: NOAA Space-Weather Intelligence
from .space_weather import router as space_weather_router
router.include_router(space_weather_router, prefix="/weather")

# Phase 8 Part 5: NOAA / satellite anomaly correlation
from .space_weather_correlation import router as space_weather_correlation_router
router.include_router(space_weather_correlation_router, prefix="/correlation")
# Phase 8 Part 6: persistent satellite anomaly intelligence.
from pathlib import Path as _AnomalyPath
from .anomaly_intelligence import create_anomaly_router as _create_anomaly_router
router.include_router(_create_anomaly_router(_AnomalyPath(__file__).resolve().parents[3]))
