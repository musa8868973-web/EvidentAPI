"""Async team-scoped maintenance window service."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.maintenance import MaintenanceWindow
from app.models.monitor import Monitor
from app.models.team import TeamRole
from app.schemas.maintenance import MaintenanceWindowCreateRequest
from app.services.team_service import get_team_for_member


async def create_maintenance_window(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    payload: MaintenanceWindowCreateRequest,
) -> MaintenanceWindow:
    """Create a maintenance window; rejects overlapping active windows for the same scope."""
    await get_team_for_member(
        session,
        team_id=team_id,
        user_id=actor_user_id,
        allowed_roles={TeamRole.OWNER, TeamRole.ADMIN},
    )
    if payload.monitor_id is not None:
        monitor = await session.scalar(
            select(Monitor).where(Monitor.id == payload.monitor_id, Monitor.team_id == team_id)
        )
        if monitor is None:
            raise NotFoundError("Monitor not found.")

    overlap_stmt = select(MaintenanceWindow.id).where(
        MaintenanceWindow.team_id == team_id,
        MaintenanceWindow.cancelled_at.is_(None),
        MaintenanceWindow.starts_at < payload.ends_at,
        MaintenanceWindow.ends_at > payload.starts_at,
    )
    if payload.monitor_id is not None:
        overlap_stmt = overlap_stmt.where(
            (MaintenanceWindow.monitor_id == payload.monitor_id)
            | (MaintenanceWindow.monitor_id.is_(None))
        )
    if await session.scalar(overlap_stmt.limit(1)) is not None:
        raise ConflictError("Overlapping active maintenance window exists for this scope.")

    window = MaintenanceWindow(
        team_id=team_id,
        monitor_id=payload.monitor_id,
        created_by=actor_user_id,
        title=payload.title,
        reason=payload.reason,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
    )
    session.add(window)
    await session.flush()
    return window


async def list_maintenance_windows(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> list[MaintenanceWindow]:
    await get_team_for_member(session, team_id=team_id, user_id=actor_user_id)
    stmt = (
        select(MaintenanceWindow)
        .where(MaintenanceWindow.team_id == team_id)
        .order_by(MaintenanceWindow.starts_at.desc())
    )
    return list((await session.scalars(stmt)).all())


async def cancel_maintenance_window(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    window_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> MaintenanceWindow:
    """Cancel a maintenance window while preserving its audit record."""
    await get_team_for_member(
        session,
        team_id=team_id,
        user_id=actor_user_id,
        allowed_roles={TeamRole.OWNER, TeamRole.ADMIN},
    )
    window = await session.scalar(
        select(MaintenanceWindow)
        .where(MaintenanceWindow.id == window_id, MaintenanceWindow.team_id == team_id)
        .with_for_update()
    )
    if window is None:
        raise NotFoundError("Maintenance window not found.")
    if window.cancelled_at is None:
        window.cancelled_at = datetime.now(UTC)
        await session.flush()
    return window
