"""Pure domain tests for monitor state and incident confirmation policy (Module 2.2)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from app.domain.incident_policy import (
    ConfirmationPolicy,
    ConfirmationType,
    evaluate_monitor_history,
)
from app.domain.monitor_state import CheckSample, HealthStatus


def _sample(
    offset_s: int,
    *,
    success: bool,
    region: str = "eu-west-1",
    status_code: int | None = 200,
    error_code: str | None = None,
    base: datetime | None = None,
) -> CheckSample:
    t0 = base or datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    return CheckSample(
        check_id=uuid.uuid4(),
        region=region,
        checked_at=t0 + timedelta(seconds=offset_s),
        success=success,
        status_code=status_code,
        error_code=error_code,
    )


def test_empty_or_stale_evidence_never_counts_as_operational() -> None:
    t0 = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    policy = ConfirmationPolicy()

    empty = evaluate_monitor_history([], policy=policy, interval_seconds=60, now=t0)
    assert empty.state.status == HealthStatus.PENDING
    assert empty.open_incident is None

    stale_check = _sample(0, success=True, base=t0)
    stale = evaluate_monitor_history(
        [stale_check],
        policy=policy,
        interval_seconds=60,
        now=t0 + timedelta(minutes=10),
    )
    assert stale.state.status == HealthStatus.UNKNOWN


def test_single_transient_failure_is_degraded_not_incident() -> None:
    t0 = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    policy = ConfirmationPolicy(failure_threshold=2, recovery_threshold=2)
    checks = [
        _sample(0, success=True, base=t0),
        _sample(60, success=False, status_code=503, base=t0),
    ]
    res = evaluate_monitor_history(
        checks,
        policy=policy,
        interval_seconds=60,
        now=t0 + timedelta(seconds=90),
    )
    assert res.state.status == HealthStatus.DEGRADED
    assert res.state.consecutive_failures == 1
    assert res.open_incident is None


def test_single_region_incident_open_and_recovery_is_order_independent() -> None:
    t0 = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    policy = ConfirmationPolicy(failure_threshold=2, recovery_threshold=2)
    c1 = _sample(0, success=True, base=t0)
    c2 = _sample(60, success=False, status_code=500, base=t0)
    c3 = _sample(120, success=False, error_code="timeout", base=t0)
    c4 = _sample(180, success=True, base=t0)
    c5 = _sample(240, success=True, base=t0)

    in_order = evaluate_monitor_history(
        [c1, c2, c3, c4, c5],
        policy=policy,
        interval_seconds=60,
        now=t0 + timedelta(seconds=260),
    )
    out_of_order = evaluate_monitor_history(
        [c5, c2, c4, c1, c3],
        policy=policy,
        interval_seconds=60,
        now=t0 + timedelta(seconds=260),
    )

    assert in_order.state.status == HealthStatus.OPERATIONAL
    assert in_order.open_incident is None
    assert len(in_order.closed_incidents) == 1
    inc = in_order.closed_incidents[0]
    assert inc.confirmation_type == ConfirmationType.SINGLE_REGION
    assert inc.opened_by_check_id == c3.check_id
    assert inc.closed_by_check_id == c5.check_id
    assert in_order == out_of_order


def test_multi_region_quorum_requires_multiple_failing_regions() -> None:
    t0 = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    policy = ConfirmationPolicy(
        failure_threshold=2,
        recovery_threshold=2,
        min_confirming_regions=2,
        active_regions_count=2,
    )

    # Only 1 region failing -> degraded, no multi-region incident
    one_region = evaluate_monitor_history(
        [
            _sample(0, success=True, region="us-east-1", base=t0),
            _sample(60, success=False, region="eu-west-1", status_code=502, base=t0),
            _sample(120, success=False, region="eu-west-1", status_code=502, base=t0),
        ],
        policy=policy,
        interval_seconds=60,
        now=t0 + timedelta(seconds=130),
    )
    assert one_region.state.status == HealthStatus.DEGRADED
    assert one_region.open_incident is None

    # Both regions failing -> multi_region incident opened
    two_regions = evaluate_monitor_history(
        [
            _sample(0, success=False, region="us-east-1", status_code=502, base=t0),
            _sample(60, success=False, region="eu-west-1", status_code=502, base=t0),
        ],
        policy=policy,
        interval_seconds=60,
        now=t0 + timedelta(seconds=70),
    )
    assert two_regions.state.status == HealthStatus.DOWN
    assert two_regions.open_incident is not None
    assert two_regions.open_incident.confirmation_type == ConfirmationType.MULTI_REGION
    assert two_regions.open_incident.confirmed_regions == ("eu-west-1", "us-east-1")
