"""Monitor request and response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.monitoring.ssrf_guard import SSRFBlockedError, validate_url_syntax

HttpMethod = Literal["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]


def _validate_http_url(value: str) -> str:
    cleaned = value.strip()
    try:
        validate_url_syntax(cleaned)
    except SSRFBlockedError as exc:
        raise ValueError(str(exc)) from exc
    return cleaned


def _validate_status_codes(codes: list[int]) -> list[int]:
    if not codes or len(codes) > 20:
        raise ValueError("expected_status_codes must contain between 1 and 20 status codes.")
    seen: list[int] = []
    for code in codes:
        if code < 100 or code > 599:
            raise ValueError("Each expected status code must be between 100 and 599.")
        if code not in seen:
            seen.append(code)
    return seen


class MonitorRequestConfig(BaseModel):
    """Sensitive request configuration encrypted at rest via AES-256-GCM."""

    model_config = ConfigDict(extra="forbid")

    headers: dict[str, str] = Field(default_factory=dict, max_length=25)
    body: str | None = Field(default=None, max_length=65536)


class MonitorCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=150)
    url: str = Field(min_length=8, max_length=2048)
    method: HttpMethod = "GET"
    expected_status_codes: list[int] = Field(default_factory=lambda: [200])
    interval_seconds: int = Field(default=60, ge=60, le=300)
    timeout_ms: int = Field(default=10000, ge=1000, le=30000)
    sla_target: Decimal = Field(default=Decimal("99.90"), ge=Decimal("0"), le=Decimal("100"))
    request_config: MonitorRequestConfig | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Monitor name must not be blank.")
        return cleaned

    @field_validator("url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        return _validate_http_url(value)

    @field_validator("method", mode="before")
    @classmethod
    def _normalize_method(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("expected_status_codes")
    @classmethod
    def _check_status_codes(cls, value: list[int]) -> list[int]:
        return _validate_status_codes(value)


class MonitorUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=150)
    url: str | None = Field(default=None, min_length=8, max_length=2048)
    method: HttpMethod | None = None
    expected_status_codes: list[int] | None = None
    interval_seconds: int | None = Field(default=None, ge=60, le=300)
    timeout_ms: int | None = Field(default=None, ge=1000, le=30000)
    sla_target: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    active: bool | None = None
    request_config: MonitorRequestConfig | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Monitor name must not be blank.")
        return cleaned

    @field_validator("url")
    @classmethod
    def _check_url(cls, value: str | None) -> str | None:
        return None if value is None else _validate_http_url(value)

    @field_validator("method", mode="before")
    @classmethod
    def _normalize_method(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("expected_status_codes")
    @classmethod
    def _check_status_codes(cls, value: list[int] | None) -> list[int] | None:
        return None if value is None else _validate_status_codes(value)


class MonitorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    team_id: uuid.UUID
    created_by: uuid.UUID
    name: str
    url: str
    method: str
    has_request_config: bool
    expected_status_codes: list[int]
    interval_seconds: int
    timeout_ms: int
    sla_target: Decimal
    active: bool
    next_run_at: datetime | None
    created_at: datetime
    updated_at: datetime
