"""Team-scoped SLA calculation and PDF report routes (README section 14)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user, require_csrf
from app.db.dependencies import get_db_session
from app.domain.uptime import compute_period_bounds
from app.models.report import Report
from app.models.user import AuthSession, User
from app.schemas.report import ReportGenerateRequest, ReportResponse, SLABreakdownResponse
from app.services import report_service

router = APIRouter(prefix="/teams/{team_id}", tags=["reports"])


@router.get(
    "/monitors/{monitor_id}/sla",
    response_model=SLABreakdownResponse,
    status_code=status.HTTP_200_OK,
)
async def get_monitor_sla(
    team_id: uuid.UUID,
    monitor_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    preset: Literal["daily", "weekly", "monthly", "custom"] = "monthly",
    period_start: datetime | None = None,
    period_end: datetime | None = None,
    timezone: str = "UTC",
) -> SLABreakdownResponse:
    try:
        ZoneInfo(timezone)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid timezone.",
        ) from exc

    if preset == "custom":
        if period_start is None or period_end is None or period_end <= period_start:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Valid period_start and period_end are required for custom range.",
            )
        start_utc = period_start.astimezone(UTC)
        end_utc = period_end.astimezone(UTC)
    else:
        start_utc, end_utc = compute_period_bounds(
            preset=preset,
            reference=datetime.now(UTC),
            report_timezone=timezone,
        )

    _, _, breakdown, _ = await report_service.compute_monitor_sla(
        db,
        team_id=team_id,
        monitor_id=monitor_id,
        actor_user_id=user.id,
        period_start=start_utc,
        period_end=end_utc,
        report_timezone=timezone,
    )
    return SLABreakdownResponse(
        period_start=breakdown.period_start,
        period_end=breakdown.period_end,
        report_timezone=breakdown.report_timezone,
        total_period_seconds=breakdown.total_period_seconds,
        excluded_maintenance_seconds=breakdown.excluded_maintenance_seconds,
        eligible_seconds=breakdown.eligible_seconds,
        observed_seconds=breakdown.observed_seconds,
        uptime_seconds=breakdown.uptime_seconds,
        downtime_seconds=breakdown.downtime_seconds,
        missing_seconds=breakdown.missing_seconds,
        uptime_pct=breakdown.uptime_pct,
        sla_target=breakdown.sla_target,
        sla_met=breakdown.sla_met,
        observed_check_count=breakdown.observed_check_count,
        successful_check_count=breakdown.successful_check_count,
        failed_check_count=breakdown.failed_check_count,
        incident_count=breakdown.incident_count,
        methodology=breakdown.methodology,
    )


@router.post(
    "/monitors/{monitor_id}/reports",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_report(
    team_id: uuid.UUID,
    monitor_id: uuid.UUID,
    payload: ReportGenerateRequest,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> Report:
    _, user = session_and_user
    report = await report_service.generate_report(
        db,
        team_id=team_id,
        monitor_id=monitor_id,
        actor_user_id=user.id,
        payload=payload,
    )
    await db.commit()
    return report


@router.get(
    "/monitors/{monitor_id}/reports",
    response_model=list[ReportResponse],
    status_code=status.HTTP_200_OK,
)
async def list_monitor_reports(
    team_id: uuid.UUID,
    monitor_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Report]:
    return await report_service.list_reports(
        db,
        team_id=team_id,
        monitor_id=monitor_id,
        actor_user_id=user.id,
        limit=limit,
        offset=offset,
    )


@router.get("/reports/{report_id}", response_model=ReportResponse, status_code=status.HTTP_200_OK)
async def get_report(
    team_id: uuid.UUID,
    report_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> Report:
    return await report_service.get_report(
        db,
        team_id=team_id,
        report_id=report_id,
        actor_user_id=user.id,
    )


@router.get("/reports/{report_id}/download", status_code=status.HTTP_200_OK)
async def download_report_pdf(
    team_id: uuid.UUID,
    report_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> Response:
    report = await report_service.get_report(
        db,
        team_id=team_id,
        report_id=report_id,
        actor_user_id=user.id,
    )
    filename = f"evidentapi-report-{report.id}-v{report.version}.pdf"
    return Response(
        content=report.pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Report-SHA256": report.pdf_sha256,
        },
    )
