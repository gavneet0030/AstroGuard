from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime, timezone
from typing import Any
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from . import store, tracking

router = APIRouter(tags=["Phase 8.7-8.10 Mission Operations"])

MAX_REPORT_ROWS = 5000
MAX_PLAYBACK_FRAMES = 500
VALID_STATUSES = {"planned", "active", "paused", "completed", "cancelled"}


def _utc(value: datetime | str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else value
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _iso(value: datetime) -> str:
    return _utc(value).isoformat()


def _ensure_extensions() -> None:
    store.initialize()
    with store._connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS phase8_mission_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mission_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                actor TEXT NOT NULL DEFAULT 'system',
                details_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        db.execute("""
            CREATE INDEX IF NOT EXISTS ix_phase8_mission_audit_mission
            ON phase8_mission_audit(mission_id, created_at)
        """)


def _audit(mission_id: int, action: str, details: dict[str, Any]) -> None:
    _ensure_extensions()
    with store._connect() as db:
        db.execute(
            "INSERT INTO phase8_mission_audit(mission_id,action,details_json,created_at) VALUES(?,?,?,?)",
            (mission_id, action, json.dumps(details, separators=(",", ":"), default=str), _iso(datetime.now(timezone.utc))),
        )


def _mission_or_404(mission_id: int) -> dict:
    item = store.get_mission(mission_id)
    if item is None:
        raise HTTPException(404, "Mission not found")
    return item


def _overlaps(start: datetime, end: datetime, other_start: str | None, other_end: str | None) -> bool:
    if not other_start or not other_end:
        return False
    left, right = _utc(other_start), _utc(other_end)
    return start < right and left < end


class ScheduleRequest(BaseModel):
    start_time: datetime
    end_time: datetime
    resource_key: str | None = Field(default=None, min_length=1, max_length=120)
    enforce_satellite_exclusivity: bool = True


class CandidateWindow(BaseModel):
    start_time: datetime
    end_time: datetime
    label: str | None = Field(default=None, max_length=120)


class PlanRequest(BaseModel):
    windows: list[CandidateWindow] = Field(min_length=1, max_length=100)
    resource_key: str | None = Field(default=None, min_length=1, max_length=120)


class PlaybackRequest(BaseModel):
    start: datetime | None = None
    duration_minutes: int = Field(default=90, ge=1, le=1440)
    step_seconds: int = Field(default=60, ge=5, le=600)
    frame_stride: int = Field(default=1, ge=1, le=100)


def _all_missions() -> list[dict]:
    return store.list_missions()[:MAX_REPORT_ROWS]


def _check_conflicts(mission_id: int, start: datetime, end: datetime, resource_key: str | None,
                     satellite_id: int | None, enforce_satellite: bool) -> list[dict]:
    conflicts = []
    for item in _all_missions():
        if int(item["id"]) == mission_id or item.get("status") in {"cancelled", "completed"}:
            continue
        if not _overlaps(start, end, item.get("start_time"), item.get("end_time")):
            continue
        same_resource = resource_key and item.get("metadata", {}).get("resource_key") == resource_key
        same_satellite = enforce_satellite and satellite_id and item.get("satellite_norad_id") == satellite_id
        if same_resource or same_satellite:
            conflicts.append({
                "mission_id": item["id"], "name": item["name"],
                "start_time": item.get("start_time"), "end_time": item.get("end_time"),
                "reason": "resource_conflict" if same_resource else "satellite_schedule_conflict",
            })
    return conflicts


@router.get("/missions/{mission_id}/audit")
def mission_audit(mission_id: int, limit: int = Query(default=100, ge=1, le=500)):
    _mission_or_404(mission_id)
    _ensure_extensions()
    with store._connect() as db:
        rows = db.execute(
            "SELECT * FROM phase8_mission_audit WHERE mission_id=? ORDER BY id DESC LIMIT ?",
            (mission_id, limit),
        ).fetchall()
    return {"mission_id": mission_id, "items": [
        {"id": row["id"], "action": row["action"], "actor": row["actor"],
         "details": json.loads(row["details_json"]), "created_at": row["created_at"]}
        for row in rows
    ]}


@router.post("/missions/{mission_id}/schedule")
def schedule_mission(mission_id: int, request: ScheduleRequest):
    mission = _mission_or_404(mission_id)
    start, end = _utc(request.start_time), _utc(request.end_time)
    if end <= start:
        raise HTTPException(422, "end_time must be after start_time")
    conflicts = _check_conflicts(
        mission_id, start, end, request.resource_key,
        mission.get("satellite_norad_id"), request.enforce_satellite_exclusivity,
    )
    if conflicts:
        raise HTTPException(409, detail={"message": "Mission scheduling conflict", "conflicts": conflicts})
    metadata = dict(mission.get("metadata") or {})
    if request.resource_key:
        metadata["resource_key"] = request.resource_key
    with store._connect() as db:
        db.execute(
            "UPDATE phase8_missions SET start_time=?,end_time=?,metadata_json=?,updated_at=? WHERE id=?",
            (_iso(start), _iso(end), json.dumps(metadata), _iso(datetime.now(timezone.utc)), mission_id),
        )
    _audit(mission_id, "mission.scheduled", {"start_time": _iso(start), "end_time": _iso(end), "resource_key": request.resource_key})
    return store.get_mission(mission_id)


@router.post("/missions/{mission_id}/plan")
def plan_mission(mission_id: int, request: PlanRequest):
    mission = _mission_or_404(mission_id)
    candidates = sorted(request.windows, key=lambda item: _utc(item.start_time))
    rejected = []
    for window in candidates:
        start, end = _utc(window.start_time), _utc(window.end_time)
        if end <= start:
            rejected.append({"label": window.label, "reason": "invalid_window"})
            continue
        conflicts = _check_conflicts(
            mission_id, start, end, request.resource_key,
            mission.get("satellite_norad_id"), True,
        )
        if conflicts:
            rejected.append({"label": window.label, "reason": "conflict", "conflicts": conflicts})
            continue
        result = schedule_mission(
            mission_id,
            ScheduleRequest(start_time=start, end_time=end, resource_key=request.resource_key),
        )
        _audit(mission_id, "mission.plan_selected", {"selected_label": window.label, "rejected_count": len(rejected)})
        return {"selected": result, "selected_window": window.model_dump(mode="json"), "rejected_candidates": rejected}
    raise HTTPException(409, detail={"message": "No conflict-free candidate window found", "rejected_candidates": rejected})


@router.get("/missions/{mission_id}/timeline")
def mission_timeline(mission_id: int):
    mission = _mission_or_404(mission_id)
    _ensure_extensions()
    with store._connect() as db:
        rows = db.execute(
            "SELECT action,details_json,created_at FROM phase8_mission_audit WHERE mission_id=? ORDER BY created_at,id",
            (mission_id,),
        ).fetchall()
    events = [{"type": row["action"], "details": json.loads(row["details_json"]), "timestamp": row["created_at"]} for row in rows]
    if mission.get("start_time"):
        events.insert(0, {"type": "mission.window_start", "timestamp": mission["start_time"], "details": {}})
    if mission.get("end_time"):
        events.append({"type": "mission.window_end", "timestamp": mission["end_time"], "details": {}})
    return {"mission_id": mission_id, "mission_name": mission["name"], "events": events}


@router.get("/tracking/{norad_id}/playback")
def satellite_playback(
    norad_id: int,
    start: datetime | None = None,
    duration_minutes: int = Query(default=90, ge=1, le=1440),
    step_seconds: int = Query(default=60, ge=5, le=600),
    frame_stride: int = Query(default=1, ge=1, le=100),
):
    try:
        record = tracking._find_satellite(norad_id)
        ground = tracking.build_ground_track(
            record=record, norad_id=norad_id,
            start_time=tracking._utc(start),
            duration_minutes=duration_minutes, step_seconds=step_seconds,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, f"Unable to generate playback: {type(exc).__name__}") from exc
    points = ground.points[::frame_stride]
    if ground.points and points[-1] is not ground.points[-1]:
        points.append(ground.points[-1])
    if len(points) > MAX_PLAYBACK_FRAMES:
        raise HTTPException(422, f"Playback exceeds {MAX_PLAYBACK_FRAMES} frames; increase frame_stride.")
    frames = [{
        "index": index, "timestamp": point.timestamp,
        "latitude": point.latitude, "longitude": point.longitude,
        "altitude_km": point.altitude_km,
    } for index, point in enumerate(points)]
    return {
        "norad_id": norad_id, "name": ground.name,
        "start_time": ground.start_time, "end_time": ground.end_time,
        "duration_minutes": ground.duration_minutes,
        "frame_count": len(frames), "frames": frames,
        "segments": [segment.model_dump(mode="json") for segment in ground.segments],
        "limitations": ground.limitations,
        "playback_model": "sampled SGP4 ground-track frames; not continuous animation telemetry",
    }


def _safe_csv_cell(value: Any) -> Any:
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def _report_payload() -> dict:
    items = _all_missions()
    return {
        "report": "AstroGuard Mission Operations",
        "generated_at": _iso(datetime.now(timezone.utc)),
        "count": len(items),
        "items": items,
        "limitations": ["Planning output only; no spacecraft commands are issued.", "Orbit predictions depend on TLE age and the documented GMST approximation."],
    }


@router.get("/reports/missions.json")
def mission_json_report():
    return _report_payload()


@router.get("/reports/missions.csv")
def mission_csv_report_v2():
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["id", "name", "objective", "satellite_norad_id", "status", "start_time", "end_time", "created_at"])
    for item in _all_missions():
        writer.writerow([_safe_csv_cell(item.get(key)) for key in (
            "id", "name", "objective", "satellite_norad_id", "status", "start_time", "end_time", "created_at"
        )])
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="astroguard-missions.csv"'},
    )


@router.get("/reports/missions.pdf")
def mission_pdf_report():
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    except ImportError as exc:
        raise HTTPException(503, "PDF export requires reportlab. Install with: python -m pip install reportlab") from exc
    payload = _report_payload()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), title="AstroGuard Mission Report")
    styles = getSampleStyleSheet()
    story = [Paragraph("AstroGuard — Mission Operations Report", styles["Title"]),
             Paragraph(f"Generated: {payload['generated_at']} | Missions: {payload['count']}", styles["Normal"]),
             Spacer(1, 14)]
    rows = [["ID", "Mission", "Satellite", "Status", "Start (UTC)", "End (UTC)"]]
    for item in payload["items"]:
        rows.append([
            str(item.get("id", "")), str(item.get("name", ""))[:70],
            str(item.get("satellite_norad_id") or "—"), str(item.get("status", "")),
            str(item.get("start_time") or "—")[:25], str(item.get("end_time") or "—")[:25],
        ])
    table = Table(rows, repeatRows=1, colWidths=[38, 190, 60, 70, 155, 155])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#16324f")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eef3f8")]),
    ]))
    story.extend([table, Spacer(1, 12), Paragraph(
        "Research/planning report only. TLE and coordinate approximations are not precision navigation or flight-safety data.",
        styles["Italic"],
    )])
    doc.build(story)
    buffer.seek(0)
    return Response(
        content=buffer.getvalue(), media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="astroguard-missions.pdf"'},
    )


@router.get("/acceptance")
def phase8_acceptance():
    _ensure_extensions()
    return {
        "phase": "8.7-8.10",
        "status": "available",
        "mission_planning": True,
        "conflict_detection": True,
        "mission_audit_timeline": True,
        "geospatial_playback": True,
        "reports": ["csv", "json", "pdf"],
        "pdf_dependency": "optional-reportlab",
        "database": "existing phase8 SQLite mission store; additive audit table",
        "safety": "research prototype; no spacecraft command execution",
    }
