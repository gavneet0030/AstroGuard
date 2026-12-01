from __future__ import annotations
import logging, math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import desc, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from astroguard_api.database.base import get_db
from astroguard_api.database.models import SatelliteAnomalyEventRecord, AuditEvent
from astroguard_api.ml_engine.inference.service import InferenceService
from .space_weather_correlation import SatelliteAnomalyEvent, evaluate_correlation

logger = logging.getLogger(__name__)
Channel = Literal["a-1", "p-1"]
ModelName = Literal["isolation_forest", "random_forest"]

class SatelliteAnomalyEvaluateRequest(BaseModel):
    channel: Channel
    model: ModelName = "isolation_forest"
    features: list[float] = Field(min_length=1, max_length=512)
    norad_id: int | None = Field(default=None, ge=1, le=999999)
    event_type: str = Field(min_length=2, max_length=100)
    observed_at: datetime
    severity: int = Field(default=3, ge=1, le=5)
    description: str | None = Field(default=None, max_length=1000)
    telemetry: dict[str, Any] = Field(default_factory=dict)
    include_space_weather: bool = True

    @field_validator("observed_at")
    @classmethod
    def aware_timestamp(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("observed_at must include timezone information.")
        return value.astimezone(timezone.utc)

    @field_validator("features")
    @classmethod
    def finite_features(cls, values):
        if any(not math.isfinite(float(v)) for v in values):
            raise ValueError("features must contain only finite numbers.")
        return values

class SatelliteAnomalyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    channel: str
    norad_id: int | None
    event_type: str
    observed_at: datetime
    severity: int
    description: str | None
    telemetry: dict[str, Any]
    model_name: str
    prediction: int
    anomaly_score: float
    correlation: dict[str, Any]
    created_at: datetime

def create_anomaly_router(project_root: str | Path) -> APIRouter:
    router = APIRouter(tags=["Satellite Anomaly Intelligence"])
    inference = InferenceService(Path(project_root).resolve() / "artifacts" / "models" / "phase3")

    @router.get("/anomalies/health")
    def health():
        return {
            "status": "available",
            "engine": "AstroGuard Satellite Anomaly Intelligence",
            "persistent_store": "satellite_anomaly_events",
            "audit_trail": True,
            "score_semantics": "model-specific raw score; not a probability",
        }

    @router.post("/anomalies/evaluate", response_model=SatelliteAnomalyRead, status_code=201)
    def evaluate(request: SatelliteAnomalyEvaluateRequest, db: Session = Depends(get_db)):
        try:
            result = inference.predict(request.channel, request.model, [request.features])
        except FileNotFoundError as exc:
            raise HTTPException(503, "Requested model artifact is unavailable.") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            logger.exception("Satellite anomaly inference failed.")
            raise HTTPException(503, "Satellite anomaly inference is unavailable.") from exc

        predictions, scores = result.get("predictions"), result.get("scores")
        if not isinstance(predictions, list) or len(predictions) != 1 or not isinstance(scores, list) or len(scores) != 1:
            raise HTTPException(502, "Model returned an invalid single-record prediction contract.")
        try:
            prediction, score = int(predictions[0]), float(scores[0])
        except (TypeError, ValueError, OverflowError) as exc:
            raise HTTPException(502, "Model returned invalid prediction values.") from exc
        if prediction not in (0, 1) or not math.isfinite(score):
            raise HTTPException(502, "Model returned out-of-contract prediction values.")

        correlation = {
            "status": "not_requested",
            "limitations": ["Space-weather correlation was not requested."],
        }
        if request.include_space_weather:
            try:
                event = SatelliteAnomalyEvent(
                    norad_id=request.norad_id,
                    event_type=request.event_type,
                    observed_at=request.observed_at,
                    severity=request.severity,
                    description=request.description,
                    telemetry=request.telemetry,
                )
                correlation = evaluate_correlation(event)
            except Exception as exc:
                logger.warning("NOAA correlation unavailable (%s).", type(exc).__name__)
                correlation = {
                    "status": "unavailable",
                    "error_type": type(exc).__name__,
                    "limitations": ["NOAA correlation unavailable; ML assessment retained independently."],
                }

        item = SatelliteAnomalyEventRecord(
            id=str(uuid4()), channel=request.channel, norad_id=request.norad_id,
            event_type=request.event_type, observed_at=request.observed_at,
            severity=request.severity, description=request.description,
            telemetry=request.telemetry, model_name=request.model,
            prediction=prediction, anomaly_score=score, correlation=correlation,
        )
        try:
            db.add(item)
            db.flush()
            db.add(AuditEvent(
                event_type="satellite.anomaly.evaluated",
                actor="system",
                resource_type="satellite_anomaly_event",
                resource_id=item.id,
                details={
                    "channel": item.channel, "norad_id": item.norad_id,
                    "event_type": item.event_type, "model_name": item.model_name,
                    "prediction": item.prediction,
                },
            ))
            db.commit()
            db.refresh(item)
            return item
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Unable to persist satellite anomaly.")
            raise HTTPException(503, "Unable to persist satellite anomaly assessment.") from exc

    @router.get("/anomalies", response_model=list[SatelliteAnomalyRead])
    def list_events(
        channel: Channel | None = None,
        norad_id: int | None = Query(default=None, ge=1, le=999999),
        limit: int = Query(default=100, ge=1, le=500),
        db: Session = Depends(get_db),
    ):
        stmt = select(SatelliteAnomalyEventRecord).order_by(
            desc(SatelliteAnomalyEventRecord.created_at),
            desc(SatelliteAnomalyEventRecord.id),
        )
        if channel is not None:
            stmt = stmt.where(SatelliteAnomalyEventRecord.channel == channel)
        if norad_id is not None:
            stmt = stmt.where(SatelliteAnomalyEventRecord.norad_id == norad_id)
        return list(db.scalars(stmt.limit(limit)).all())

    @router.get("/anomalies/{event_id}", response_model=SatelliteAnomalyRead)
    def get_event(event_id: str, db: Session = Depends(get_db)):
        item = db.get(SatelliteAnomalyEventRecord, event_id)
        if item is None:
            raise HTTPException(404, "Satellite anomaly event not found.")
        return item

    return router