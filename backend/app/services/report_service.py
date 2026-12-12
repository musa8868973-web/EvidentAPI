"""Async SLA calculation and ReportLab PDF report generation service."""

from __future__ import annotations

import hashlib
import io
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.domain.monitor_state import CheckSample
from app.domain.uptime import (
    TimeInterval,
    UptimeBreakdown,
    calculate_sla_metrics,
    compute_period_bounds,
)
from app.models.check import Check
from app.models.incident import Incident
from app.models.maintenance import MaintenanceWindow
from app.models.monitor import Monitor
from app.models.report import Report
from app.models.team import Team, TeamRole
from app.schemas.report import ReportGenerateRequest
from app.services.team_service import get_team_for_member

REPORT_DISCLAIMER = (
    "Notice: This report is provider-generated operational evidence produced by EvidentAPI from "
    "recorded monitoring checks. It does not constitute independent third-party certification or "
    "automatic SOC 2 compliance."
)


def render_sla_pdf(
    *,
    team_name: str,
    monitor: Monitor,
    breakdown: UptimeBreakdown,
    incidents: list[Incident],
    version: int,
) -> bytes:
    """Render an enterprise SLA & reliability PDF document using ReportLab."""
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=LETTER)
    width, height = LETTER
    tz = ZoneInfo(breakdown.report_timezone)

    y = height - 54
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(54, y, "EvidentAPI — SLA & Reliability Report")
    y -= 20
    pdf.setFont("Helvetica", 10)
    pdf.drawString(
        54,
        y,
        f"Team: {team_name}   |   Monitor: {monitor.name} ({monitor.method} {monitor.url})",
    )
    y -= 16
    start_local = breakdown.period_start.astimezone(tz).isoformat()
    end_local = breakdown.period_end.astimezone(tz).isoformat()
    pdf.drawString(
        54,
        y,
        f"Period ({breakdown.report_timezone}): {start_local} to {end_local} | v{version}",
    )

    y -= 28
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(54, y, "Reliability & SLA Summary")
    y -= 18
    pdf.setFont("Helvetica", 10)
    summary_lines = [
        f"Measured Uptime: {breakdown.uptime_pct}%   |   SLA Target: {breakdown.sla_target}%   |   "
        f"SLA Met: {'YES' if breakdown.sla_met else 'NO'}",
        f"Observed Duration: {breakdown.observed_seconds}s   |   "
        f"Uptime: {breakdown.uptime_seconds}s   |   Downtime: {breakdown.downtime_seconds}s",
        f"Missing Evidence Duration: {breakdown.missing_seconds}s   |   "
        f"Excluded Maintenance: {breakdown.excluded_maintenance_seconds}s",
        f"Checks Observed: {breakdown.observed_check_count} "
        f"(OK: {breakdown.successful_check_count}, Failed: {breakdown.failed_check_count}) "
        f"| Incidents: {breakdown.incident_count}",
    ]
    for line in summary_lines:
        pdf.drawString(54, y, line)
        y -= 15

    y -= 14
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(54, y, "Calculation Methodology")
    y -= 16
    pdf.setFont("Helvetica", 9)
    pdf.drawString(54, y, breakdown.methodology[:105])
    y -= 13
    if len(breakdown.methodology) > 105:
        pdf.drawString(54, y, breakdown.methodology[105:210])
        y -= 13

    y -= 14
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(54, y, f"Incidents in Period ({len(incidents)})")
    y -= 16
    pdf.setFont("Helvetica", 9)
    if not incidents:
        pdf.drawString(54, y, "No confirmed incidents recorded during this reporting period.")
        y -= 14
    else:
        for inc in incidents[:15]:
            end_str = inc.ended_at.astimezone(tz).isoformat() if inc.ended_at else "OPEN"
            pdf.drawString(
                54,
                y,
                f"- [{inc.severity.upper()}] {inc.started_at.astimezone(tz).isoformat()} -> "
                f"{end_str}: {inc.reason[:75]}",
            )
            y -= 13
            if y < 90:
                pdf.showPage()
                y = height - 54
                pdf.setFont("Helvetica", 9)

    pdf.setFont("Helvetica-Oblique", 8)
    pdf.drawString(54, 48, REPORT_DISCLAIMER[:105])
    pdf.drawString(54, 36, REPORT_DISCLAIMER[105:])
    pdf.save()
    return buf.getvalue()


async def compute_monitor_sla(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    monitor_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    period_start: datetime,
    period_end: datetime,
    report_timezone: str = "UTC",
) -> tuple[Team, Monitor, UptimeBreakdown, list[Incident]]:
    """Compute SLA breakdown for a team-scoped monitor."""
    team, _ = await get_team_for_member(session, team_id=team_id, user_id=actor_user_id)
    monitor = await session.scalar(
        select(Monitor).where(Monitor.id == monitor_id, Monitor.team_id == team_id)
    )
    if monitor is None:
        raise NotFoundError("Monitor not found.")

    checks = list(
        (
            await session.scalars(
                select(Check)
                .where(
                    Check.monitor_id == monitor.id,
                    Check.checked_at >= period_start,
                    Check.checked_at < period_end,
                )
                .order_by(Check.checked_at.asc())
            )
        ).all()
    )
    samples = [
        CheckSample(
            check_id=c.id,
            region=c.region,
            checked_at=c.checked_at,
            success=c.success,
            status_code=c.status_code,
            error_code=c.error_code,
        )
        for c in checks
    ]

    maint_rows = list(
        (
            await session.scalars(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.team_id == team_id,
                    MaintenanceWindow.cancelled_at.is_(None),
                    MaintenanceWindow.starts_at < period_end,
                    MaintenanceWindow.ends_at > period_start,
                    or_(
                        MaintenanceWindow.monitor_id.is_(None),
                        MaintenanceWindow.monitor_id == monitor.id,
                    ),
                )
            )
        ).all()
    )
    maint_intervals = [TimeInterval(m.starts_at, m.ends_at) for m in maint_rows]

    incidents = list(
        (
            await session.scalars(
                select(Incident)
                .where(
                    Incident.monitor_id == monitor.id,
                    Incident.started_at < period_end,
                    or_(Incident.ended_at.is_(None), Incident.ended_at > period_start),
                )
                .order_by(Incident.started_at.asc())
            )
        ).all()
    )

    breakdown = calculate_sla_metrics(
        samples,
        maintenance_windows=maint_intervals,
        period_start=period_start,
        period_end=period_end,
        interval_seconds=monitor.interval_seconds,
        sla_target=monitor.sla_target,
        incident_count=len(incidents),
        report_timezone=report_timezone,
    )
    return team, monitor, breakdown, incidents


async def generate_report(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    monitor_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    payload: ReportGenerateRequest,
    now: datetime | None = None,
) -> Report:
    """Generate and persist a versioned SLA PDF report with SHA-256 hash and snapshot."""
    await get_team_for_member(
        session,
        team_id=team_id,
        user_id=actor_user_id,
        allowed_roles={TeamRole.OWNER, TeamRole.ADMIN},
    )
    ref_now = now or datetime.now(UTC)
    if payload.preset == "custom":
        if payload.period_start is None or payload.period_end is None:
            raise ValueError("period_start and period_end are required for custom preset.")
        period_start = payload.period_start.astimezone(UTC)
        period_end = payload.period_end.astimezone(UTC)
    else:
        period_start, period_end = compute_period_bounds(
            preset=payload.preset,
            reference=ref_now,
            report_timezone=payload.timezone,
        )

    await session.scalar(
        select(Monitor.id)
        .where(Monitor.id == monitor_id, Monitor.team_id == team_id)
        .with_for_update()
    )
    team, monitor, breakdown, incidents = await compute_monitor_sla(
        session,
        team_id=team_id,
        monitor_id=monitor_id,
        actor_user_id=actor_user_id,
        period_start=period_start,
        period_end=period_end,
        report_timezone=payload.timezone,
    )

    max_ver = await session.scalar(
        select(func.coalesce(func.max(Report.version), 0)).where(
            Report.monitor_id == monitor.id,
            Report.period_start == period_start,
            Report.period_end == period_end,
        )
    )
    version = int(max_ver or 0) + 1

    pdf_bytes = render_sla_pdf(
        team_name=team.name,
        monitor=monitor,
        breakdown=breakdown,
        incidents=incidents,
        version=version,
    )
    pdf_sha256 = hashlib.sha256(pdf_bytes).hexdigest()

    snapshot = {
        "total_period_seconds": breakdown.total_period_seconds,
        "excluded_maintenance_seconds": breakdown.excluded_maintenance_seconds,
        "eligible_seconds": breakdown.eligible_seconds,
        "observed_seconds": breakdown.observed_seconds,
        "uptime_seconds": breakdown.uptime_seconds,
        "downtime_seconds": breakdown.downtime_seconds,
        "missing_seconds": breakdown.missing_seconds,
        "observed_check_count": breakdown.observed_check_count,
        "successful_check_count": breakdown.successful_check_count,
        "failed_check_count": breakdown.failed_check_count,
        "methodology": breakdown.methodology,
        "disclaimer": REPORT_DISCLAIMER,
    }

    report = Report(
        team_id=team.id,
        monitor_id=monitor.id,
        generated_by=actor_user_id,
        version=version,
        period_start=period_start,
        period_end=period_end,
        timezone=payload.timezone,
        uptime_pct=breakdown.uptime_pct,
        downtime_seconds=breakdown.downtime_seconds,
        missing_seconds=breakdown.missing_seconds,
        excluded_maintenance_seconds=breakdown.excluded_maintenance_seconds,
        sla_target_snapshot=monitor.sla_target,
        sla_met=breakdown.sla_met,
        incident_count=breakdown.incident_count,
        calculation_snapshot=snapshot,
        pdf_sha256=pdf_sha256,
        pdf_bytes=pdf_bytes,
    )
    session.add(report)
    await session.flush()
    return report


async def list_reports(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    monitor_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> list[Report]:
    await get_team_for_member(session, team_id=team_id, user_id=actor_user_id)
    stmt = (
        select(Report)
        .where(Report.team_id == team_id, Report.monitor_id == monitor_id)
        .order_by(Report.generated_at.desc(), Report.version.desc())
        .limit(limit)
        .offset(offset)
    )
    return list((await session.scalars(stmt)).all())


async def get_report(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    report_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> Report:
    await get_team_for_member(session, team_id=team_id, user_id=actor_user_id)
    report = await session.scalar(
        select(Report).where(Report.id == report_id, Report.team_id == team_id)
    )
    if report is None:
        raise NotFoundError("Report not found.")
    return report
