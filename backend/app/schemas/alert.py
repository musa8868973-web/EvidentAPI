"""Alert channel, rule, and delivery schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.alert import AlertChannelType, AlertDeliveryStatus, AlertEventType
from app.monitoring.ssrf_guard import SSRFBlockedError, validate_url_syntax
from app.schemas.auth import normalize_email


class AlertChannelCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: AlertChannelType
    name: str = Field(min_length=1, max_length=100)
    email: str | None = Field(default=None, max_length=255)
    webhook_url: str | None = Field(default=None, max_length=2048)
    webhook_secret: str | None = Field(default=None, min_length=16, max_length=256)

    @model_validator(mode="after")
    def _validate_channel_config(self) -> AlertChannelCreateRequest:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Channel name must not be blank.")
        if self.type == AlertChannelType.EMAIL:
            if not self.email:
                raise ValueError("email is required for email alert channels.")
            self.email = normalize_email(self.email)
        elif self.type == AlertChannelType.WEBHOOK:
            if not self.webhook_url or not self.webhook_secret:
                raise ValueError(
                    "webhook_url and webhook_secret are required for webhook channels."
                )
            try:
                scheme, _, _ = validate_url_syntax(self.webhook_url)
            except SSRFBlockedError as exc:
                raise ValueError(str(exc)) from exc
            if scheme != "https":
                raise ValueError("Webhook URL must use https://.")
        return self


class AlertChannelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    team_id: uuid.UUID
    type: AlertChannelType
    name: str
    active: bool
    created_at: datetime


class AlertRuleCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_channel_id: uuid.UUID
    monitor_id: uuid.UUID | None = None
    cooldown_seconds: int = Field(default=300, ge=0, le=86400)
    notify_on_open: bool = True
    notify_on_resolve: bool = True


class AlertRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    team_id: uuid.UUID
    monitor_id: uuid.UUID | None
    alert_channel_id: uuid.UUID
    cooldown_seconds: int
    notify_on_open: bool
    notify_on_resolve: bool
    active: bool
    created_at: datetime


class AlertEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_id: uuid.UUID
    alert_channel_id: uuid.UUID
    event_type: AlertEventType
    status: AlertDeliveryStatus
    attempts: int
    next_attempt_at: datetime
    sent_at: datetime | None
    last_error: str | None
    created_at: datetime
