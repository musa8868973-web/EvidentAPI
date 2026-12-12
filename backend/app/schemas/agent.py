"""Pydantic schemas for probe agent HTTPS endpoints (strict extra=forbid)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AgentLeaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_jobs: int = Field(default=10, ge=1, le=50)
    lease_seconds: int = Field(default=60, ge=15, le=300)


class LeasedJobPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: uuid.UUID
    monitor_id: uuid.UUID
    url: str
    method: str
    expected_status_codes: list[int]
    timeout_ms: int
    scheduled_at: datetime
    lease_expires_at: datetime
    lease_token: str
    request_config: dict[str, Any] | None = None


class AgentLeaseResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jobs: list[LeasedJobPayload]


class AgentResultRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lease_token: str = Field(min_length=16, max_length=256)
    checked_at: datetime
    status_code: int | None = Field(default=None, ge=100, le=599)
    response_ms: int | None = Field(default=None, ge=0, le=300000)
    success: bool
    error_code: str | None = Field(default=None, max_length=80)
    error_message: str | None = Field(default=None, max_length=500)


class AgentResultResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check_id: uuid.UUID
    duplicate: bool = False


class AgentHeartbeatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_version: str = Field(default="0.1.0", min_length=1, max_length=40)


class AgentHeartbeatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: uuid.UUID
    region: str
    last_seen_at: datetime
