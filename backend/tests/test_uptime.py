"""SLA & uptime engine unit tests (Phase 3.3)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.domain.monitor_state import CheckSample
from app.domain.uptime import (
    TimeInterval,
    calculate_sla_metrics,
    compute_period_bounds,
    merge_intervals,
)


def _chk(offset_s: int, *, success: bool, base: datetime) -> CheckSample:
    return CheckSample(
        check_id=uuid.uuid4(),
        region="eu-west-1",
        checked_at=base + timedelta(seconds=offset_s),
        success=success,
        status_code=200 if success else 503,
    )


def test_merge_intervals_merges_overlaps() -> None:
    t0 = datetime(2026, 12, 11, 0, 0, tzinfo=UTC)
    merged = merge_intervals(
        [
            TimeInterval(t0, t0 + timedelta(minutes=10)),
            TimeInterval(t0 + timedelta(minutes=5), t0 + timedelta(minutes=15)),
            TimeInterval(t0 + timedelta(minutes=20), t0 + timedelta(minutes=25)),
        ]
    )
    assert merged == [
        TimeInterval(t0, t0 + timedelta(minutes=15)),
        TimeInterval(t0 + timedelta(minutes=20), t0 + timedelta(minutes=25)),
    ]


def test_compute_period_bounds_respects_timezone() -> None:
    ref = datetime(2026, 12, 11, 2, 0, tzinfo=UTC)
    start, end = compute_period_bounds(
        preset="daily", reference=ref, report_timezone="Asia/Karachi"
    )
    # Asia/Karachi is UTC+5 -> 02:00 UTC is 07:00 local on Dec 11; day starts Dec 10 19:00 UTC.
    assert start == datetime(2026, 12, 10, 19, 0, tzinfo=UTC)
    assert end == datetime(2026, 12, 11, 19, 0, tzinfo=UTC)


def test_calculate_sla_metrics_tracks_missing_evidence_and_excludes_maintenance() -> None:
    t0 = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    t1 = t0 + timedelta(minutes=10)  # 600s total

    # 10 checks at 60s spacing: 0..240s success (5 checks = 300s), 300s missing gap,
    # 360..420s inside maintenance, 480s fail (60s), 540s success (60s)
    checks = [
        _chk(0, success=True, base=t0),
        _chk(60, success=True, base=t0),
        _chk(120, success=True, base=t0),
        _chk(180, success=True, base=t0),
        _chk(240, success=True, base=t0),
        _chk(360, success=False, base=t0),  # inside maintenance -> excluded
        _chk(480, success=False, base=t0),
        _chk(540, success=True, base=t0),
    ]
    maint = [TimeInterval(t0 + timedelta(minutes=6), t0 + timedelta(minutes=8))]

    res = calculate_sla_metrics(
        checks,
        maintenance_windows=maint,
        period_start=t0,
        period_end=t1,
        interval_seconds=60,
        sla_target=Decimal("99.00"),
        incident_count=1,
    )
    assert res.total_period_seconds == 600
    assert res.excluded_maintenance_seconds == 120
    assert res.eligible_seconds == 480
    assert res.uptime_seconds == 360
    assert res.downtime_seconds == 60
    assert res.observed_seconds == 420
    assert res.missing_seconds == 60
    assert res.uptime_pct == Decimal("85.714")
    assert res.sla_met is False


def test_zero_observed_evidence_never_meets_sla() -> None:
    t0 = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    res = calculate_sla_metrics(
        [],
        maintenance_windows=[],
        period_start=t0,
        period_end=t0 + timedelta(hours=1),
        interval_seconds=60,
        sla_target=Decimal("99.90"),
        incident_count=0,
    )
    assert res.uptime_pct == Decimal("0.000")
    assert res.sla_met is False
    assert res.missing_seconds == 3600
