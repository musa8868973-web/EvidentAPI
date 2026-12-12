"""Maintenance window schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MaintenanceWindowCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    monitor_id: uuid.UUID | None = None
    title: str = Field(min_length=1, max_length=150)
    reason: str = Field(default="", max_length=500)
    starts_at: datetime
    ends_at: datetime

    @model_validator(mode="after")
    def _validate_window(self) -> MaintenanceWindowCreateRequest:
        self.title = self.title.strip()
        if not self.title:
            raise ValueError("Title must not be blank.")
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("starts_at and ends_at must be timezone-aware.")
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at.")
        return self


class MaintenanceWindowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    team_id: uuid.UUID
    monitor_id: uuid.UUID | None
    created_by: uuid.UUID
    title: str
    reason: str
    starts_at: datetime
    ends_at: datetime
    cancelled_at: datetime | None
    created_at: datetime
