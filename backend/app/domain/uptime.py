"""Pure SLA & uptime calculation engine (stdlib only)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from app.domain.monitor_state import CheckSample


@dataclass(frozen=True)
class TimeInterval:
    """Half-open UTC interval [start, end)."""

    start: datetime
    end: datetime


@dataclass(frozen=True)
class UptimeBreakdown:
    """Transparent SLA & uptime calculation breakdown."""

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


def merge_intervals(intervals: list[TimeInterval]) -> list[TimeInterval]:
    """Merge overlapping or adjacent intervals."""
    valid = sorted((i for i in intervals if i.end > i.start), key=lambda x: (x.start, x.end))
    if not valid:
        return []
    merged: list[TimeInterval] = [valid[0]]
    for current in valid[1:]:
        prev = merged[-1]
        if current.start <= prev.end:
            merged[-1] = TimeInterval(prev.start, max(prev.end, current.end))
        else:
            merged.append(current)
    return merged


def _subtract_intervals(base: TimeInterval, exclusions: list[TimeInterval]) -> list[TimeInterval]:
    """Subtract merged ``exclusions`` from ``base``."""
    remaining: list[TimeInterval] = []
    cursor = base.start
    for ex in exclusions:
        if ex.end <= cursor:
            continue
        if ex.start >= base.end:
            break
        if ex.start > cursor:
            remaining.append(TimeInterval(cursor, min(ex.start, base.end)))
        cursor = max(cursor, min(ex.end, base.end))
        if cursor >= base.end:
            break
    if cursor < base.end:
        remaining.append(TimeInterval(cursor, base.end))
    return remaining


def _in_any_interval(ts: datetime, intervals: list[TimeInterval]) -> bool:
    return any(iv.start <= ts < iv.end for iv in intervals)


def compute_period_bounds(
    *,
    preset: str,
    reference: datetime,
    report_timezone: str = "UTC",
) -> tuple[datetime, datetime]:
    """Compute UTC [period_start, period_end) for daily, weekly, or monthly reports."""
    tz = ZoneInfo(report_timezone)
    local = reference.astimezone(tz)
    if preset == "daily":
        start_local = local.replace(hour=0, minute=0, second=0, microsecond=0)
        end_local = start_local + timedelta(days=1)
    elif preset == "weekly":
        start_local = (local - timedelta(days=local.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        end_local = start_local + timedelta(days=7)
    elif preset == "monthly":
        start_local = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if start_local.month == 12:
            end_local = start_local.replace(year=start_local.year + 1, month=1)
        else:
            end_local = start_local.replace(month=start_local.month + 1)
    else:
        raise ValueError(f"Unsupported period preset: {preset}")
    return start_local.astimezone(UTC), end_local.astimezone(UTC)


def calculate_sla_metrics(
    checks: list[CheckSample],
    *,
    maintenance_windows: list[TimeInterval],
    period_start: datetime,
    period_end: datetime,
    interval_seconds: int,
    sla_target: Decimal,
    incident_count: int,
    report_timezone: str = "UTC",
) -> UptimeBreakdown:
    """Calculate uptime, downtime, missing evidence, and SLA compliance.

    Missing evidence is never counted as operational/success.
    """
    if period_end <= period_start:
        raise ValueError("period_end must be after period_start.")
    ZoneInfo(report_timezone)  # validate timezone name

    base = TimeInterval(period_start, period_end)
    total_period_seconds = int((period_end - period_start).total_seconds())

    clipped_maint = [
        TimeInterval(max(m.start, period_start), min(m.end, period_end))
        for m in maintenance_windows
        if m.end > period_start and m.start < period_end
    ]
    merged_maint = merge_intervals(clipped_maint)
    excluded_maintenance_seconds = sum(
        int((m.end - m.start).total_seconds()) for m in merged_maint
    )
    eligible_intervals = _subtract_intervals(base, merged_maint)
    eligible_seconds = sum(int((iv.end - iv.start).total_seconds()) for iv in eligible_intervals)

    ordered = sorted(
        (c for c in checks if period_start <= c.checked_at < period_end),
        key=lambda c: (c.checked_at, c.check_id),
    )
    eligible_checks = [c for c in ordered if not _in_any_interval(c.checked_at, merged_maint)]

    uptime_seconds = 0
    downtime_seconds = 0
    successful_count = 0
    failed_count = 0

    for idx, chk in enumerate(eligible_checks):
        if idx + 1 < len(eligible_checks):
            raw_span = int((eligible_checks[idx + 1].checked_at - chk.checked_at).total_seconds())
            span = min(max(0, raw_span), interval_seconds)
        else:
            raw_span = int((period_end - chk.checked_at).total_seconds())
            span = min(max(0, raw_span), interval_seconds)

        if chk.success:
            successful_count += 1
            uptime_seconds += span
        else:
            failed_count += 1
            downtime_seconds += span

    observed_seconds = min(eligible_seconds, uptime_seconds + downtime_seconds)
    missing_seconds = max(0, eligible_seconds - observed_seconds)

    if observed_seconds == 0:
        uptime_pct = Decimal("0.000")
        sla_met = False
    else:
        pct = (Decimal(uptime_seconds) / Decimal(observed_seconds)) * Decimal("100")
        uptime_pct = pct.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
        sla_met = uptime_pct >= sla_target

    methodology = (
        "Observed availability = (observed_uptime_seconds / observed_seconds) * 100, "
        "excluding merged active maintenance windows. Unmonitored gaps (missing_seconds) "
        "are tracked separately and never counted as successful checks."
    )

    return UptimeBreakdown(
        period_start=period_start,
        period_end=period_end,
        report_timezone=report_timezone,
        total_period_seconds=total_period_seconds,
        excluded_maintenance_seconds=excluded_maintenance_seconds,
        eligible_seconds=eligible_seconds,
        observed_seconds=observed_seconds,
        uptime_seconds=uptime_seconds,
        downtime_seconds=downtime_seconds,
        missing_seconds=missing_seconds,
        uptime_pct=uptime_pct,
        sla_target=sla_target,
        sla_met=sla_met,
        observed_check_count=len(eligible_checks),
        successful_check_count=successful_count,
        failed_check_count=failed_count,
        incident_count=incident_count,
        methodology=methodology,
    )
