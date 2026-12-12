"""Pure deterministic incident detection and state-machine policy (stdlib only)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.domain.monitor_state import (
    CheckSample,
    HealthStatus,
    MonitorStateSnapshot,
    is_evidence_stale,
)


class ConfirmationType(StrEnum):
    """Evidence basis for an incident."""

    SINGLE_REGION = "single_region"
    MULTI_REGION = "multi_region"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


@dataclass(frozen=True)
class ConfirmationPolicy:
    """Configurable failure/recovery thresholds and regional quorum rules."""

    failure_threshold: int = 2
    recovery_threshold: int = 2
    min_confirming_regions: int = 1
    active_regions_count: int = 1

    def __post_init__(self) -> None:
        if self.failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        if self.recovery_threshold < 1:
            raise ValueError("recovery_threshold must be >= 1")
        if self.min_confirming_regions < 1:
            raise ValueError("min_confirming_regions must be >= 1")
        if self.active_regions_count < 1:
            raise ValueError("active_regions_count must be >= 1")


@dataclass(frozen=True)
class IncidentWindow:
    """A confirmed incident derived deterministically from ordered check history."""

    started_at: datetime
    ended_at: datetime | None
    opened_by_check_id: UUID
    closed_by_check_id: UUID | None
    confirmation_type: ConfirmationType
    confirmed_regions: tuple[str, ...]
    reason: str


@dataclass(frozen=True)
class EvaluationResult:
    """Complete deterministic output from replaying a monitor's check history."""

    state: MonitorStateSnapshot
    open_incident: IncidentWindow | None
    closed_incidents: tuple[IncidentWindow, ...]


def _latest_region_failures(latest_by_region: dict[str, CheckSample]) -> tuple[str, ...]:
    return tuple(
        sorted(region for region, sample in latest_by_region.items() if not sample.success)
    )


def _format_failure_reason(sample: CheckSample) -> str:
    if sample.error_code:
        return f"Check failed with {sample.error_code} in region {sample.region}"
    if sample.status_code is not None:
        return f"Unexpected HTTP status {sample.status_code} in region {sample.region}"
    return f"Check failed in region {sample.region}"


def evaluate_monitor_history(
    checks: list[CheckSample],
    *,
    policy: ConfirmationPolicy,
    interval_seconds: int,
    now: datetime,
    initial_timestamp: datetime | None = None,
) -> EvaluationResult:
    """Deterministically derive monitor state and incidents from ordered checks.

    Unknown or missing evidence never counts as ``operational``.
    """
    ordered = sorted(checks, key=lambda c: (c.checked_at, c.check_id))
    if not ordered:
        return EvaluationResult(
            state=MonitorStateSnapshot(
                status=HealthStatus.PENDING,
                consecutive_failures=0,
                last_check_id=None,
                last_checked_at=None,
                status_changed_at=initial_timestamp or now,
            ),
            open_incident=None,
            closed_incidents=(),
        )

    consecutive_failures = 0
    consecutive_successes = 0
    latest_by_region: dict[str, CheckSample] = {}
    current_status = HealthStatus.PENDING
    status_changed_at = ordered[0].checked_at
    open_incident: IncidentWindow | None = None
    closed_incidents: list[IncidentWindow] = []

    for sample in ordered:
        latest_by_region[sample.region] = sample

        if sample.success:
            consecutive_failures = 0
            consecutive_successes += 1

            if open_incident is not None:
                if consecutive_successes >= policy.recovery_threshold:
                    closed_incidents.append(
                        IncidentWindow(
                            started_at=open_incident.started_at,
                            ended_at=sample.checked_at,
                            opened_by_check_id=open_incident.opened_by_check_id,
                            closed_by_check_id=sample.check_id,
                            confirmation_type=open_incident.confirmation_type,
                            confirmed_regions=open_incident.confirmed_regions,
                            reason=open_incident.reason,
                        )
                    )
                    open_incident = None
                    new_status = HealthStatus.OPERATIONAL
                else:
                    new_status = HealthStatus.DOWN
            else:
                new_status = HealthStatus.OPERATIONAL
        else:
            consecutive_successes = 0
            consecutive_failures += 1
            failing_regions = _latest_region_failures(latest_by_region)

            if open_incident is not None:
                new_status = HealthStatus.DOWN
            elif consecutive_failures >= policy.failure_threshold:
                if policy.min_confirming_regions == 1:
                    conf_type = ConfirmationType.SINGLE_REGION
                    can_confirm = True
                elif policy.active_regions_count < policy.min_confirming_regions:
                    conf_type = ConfirmationType.INSUFFICIENT_EVIDENCE
                    can_confirm = False
                elif len(failing_regions) >= policy.min_confirming_regions:
                    conf_type = ConfirmationType.MULTI_REGION
                    can_confirm = True
                else:
                    conf_type = ConfirmationType.INSUFFICIENT_EVIDENCE
                    can_confirm = False

                if can_confirm:
                    open_incident = IncidentWindow(
                        started_at=sample.checked_at,
                        ended_at=None,
                        opened_by_check_id=sample.check_id,
                        closed_by_check_id=None,
                        confirmation_type=conf_type,
                        confirmed_regions=failing_regions,
                        reason=_format_failure_reason(sample),
                    )
                    new_status = HealthStatus.DOWN
                else:
                    new_status = HealthStatus.DEGRADED
            else:
                new_status = HealthStatus.DEGRADED

        if new_status != current_status:
            current_status = new_status
            status_changed_at = sample.checked_at

    last = ordered[-1]
    if is_evidence_stale(
        last_checked_at=last.checked_at,
        now=now,
        interval_seconds=interval_seconds,
    ):
        if current_status != HealthStatus.UNKNOWN and open_incident is None:
            current_status = HealthStatus.UNKNOWN
            status_changed_at = now

    return EvaluationResult(
        state=MonitorStateSnapshot(
            status=current_status,
            consecutive_failures=consecutive_failures,
            last_check_id=last.check_id,
            last_checked_at=last.checked_at,
            status_changed_at=status_changed_at,
        ),
        open_incident=open_incident,
        closed_incidents=tuple(closed_incidents),
    )
