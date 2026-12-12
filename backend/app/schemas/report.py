"""SLA summary and PDF report schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SLABreakdownResponse(BaseModel):
    period_start: datetime
    period_end: datetime
    report_timezone: str
    total_period_seconds: int
    excluded_maintenance_seconds: int
    eligible_seconds: int
    observed_seconds: int
    uptime_seconds: int
    downtime_seconds: int
    missing_seconds: int
    uptime_pct: Decimal
    sla_target: Decimal
    sla_met: bool
    observed_check_count: int
    successful_check_count: int
    failed_check_count: int
    incident_count: int
    methodology: str


class ReportGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preset: Literal["daily", "weekly", "monthly", "custom"] = "monthly"
    period_start: datetime | None = None
    period_end: datetime | None = None
    timezone: str = Field(default="UTC", min_length=1, max_length=64)

    @field_validator("timezone")
    @classmethod
    def _check_tz(cls, value: str) -> str:
        ZoneInfo(value)
        return value

    @model_validator(mode="after")
    def _check_custom_bounds(self) -> ReportGenerateRequest:
        if self.preset == "custom":
            if self.period_start is None or self.period_end is None:
                raise ValueError("period_start and period_end are required for custom preset.")
            if self.period_start.tzinfo is None or self.period_end.tzinfo is None:
                raise ValueError("period_start and period_end must be timezone-aware.")
            if self.period_end <= self.period_start:
                raise ValueError("period_end must be after period_start.")
        return self


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    team_id: uuid.UUID
    monitor_id: uuid.UUID
    generated_by: uuid.UUID
    version: int
    period_start: datetime
    period_end: datetime
    timezone: str
    uptime_pct: Decimal
    downtime_seconds: int
    missing_seconds: int
    excluded_maintenance_seconds: int
    sla_target_snapshot: Decimal
    sla_met: bool
    incident_count: int
    calculation_snapshot: dict[str, Any]
    pdf_sha256: str
    generated_at: datetime
