"""Pure monitor-state derivation and staleness rules (stdlib only)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID


class HealthStatus(StrEnum):
    """Derived operational status for a monitor."""

    OPERATIONAL = "operational"
    DEGRADED = "degraded"
    DOWN = "down"
    PENDING = "pending"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class CheckSample:
    """Minimal immutable check observation for pure domain evaluation."""

    check_id: UUID
    region: str
    checked_at: datetime
    success: bool
    status_code: int | None = None
    error_code: str | None = None


@dataclass(frozen=True)
class MonitorStateSnapshot:
    """Derived monitor state produced from persisted check history."""

    status: HealthStatus
    consecutive_failures: int
    last_check_id: UUID | None
    last_checked_at: datetime | None
    status_changed_at: datetime


def is_evidence_stale(
    *,
    last_checked_at: datetime | None,
    now: datetime,
    interval_seconds: int,
    grace_multiplier: int = 2,
) -> bool:
    """Return True when recent monitoring evidence is missing beyond the allowed window."""
    if last_checked_at is None:
        return False
    max_age = timedelta(seconds=max(60, interval_seconds * grace_multiplier))
    return (now - last_checked_at) > max_age
