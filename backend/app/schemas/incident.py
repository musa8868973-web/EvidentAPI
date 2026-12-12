"""Incident schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.incident import IncidentSeverity, IncidentStatus


class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    monitor_id: uuid.UUID
    started_at: datetime
    ended_at: datetime | None
    severity: IncidentSeverity
    status: IncidentStatus
    acknowledged_by: uuid.UUID | None
    acknowledged_at: datetime | None
    confirmation_type: str
    opened_by_check_id: uuid.UUID | None
    closed_by_check_id: uuid.UUID | None
    reason: str
    confirmed_regions: list[str]
    created_at: datetime


class IncidentCheckTimelineItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    region: str
    checked_at: datetime
    status_code: int | None
    response_ms: int | None
    success: bool
    error_code: str | None


class IncidentTimelineResponse(BaseModel):
    incident: IncidentResponse
    checks: list[IncidentCheckTimelineItem]
