from __future__ import annotations
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field

class MissionCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    objective: str = Field(min_length=3, max_length=2000)
    satellite_norad_id: Optional[int] = Field(default=None, gt=0)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    status: str = Field(default="planned", pattern="^(planned|active|paused|completed|cancelled)$")
    metadata: dict = Field(default_factory=dict)

class MissionUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    objective: Optional[str] = Field(default=None, min_length=3, max_length=2000)
    status: Optional[str] = Field(default=None, pattern="^(planned|active|paused|completed|cancelled)$")
    metadata: Optional[dict] = None

class PassRequest(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    altitude_m: float = Field(default=0, ge=-500, le=10000)
    hours: int = Field(default=24, ge=1, le=72)
    minimum_elevation_deg: float = Field(default=10, ge=0, le=90)
    step_seconds: int = Field(default=30, ge=5, le=300)