"""Async team-scoped incident management service."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.check import Check
from app.models.incident import Incident, IncidentStatus
from app.models.monitor import Monitor
from app.models.team import TeamRole
from app.services.team_service import get_team_for_member


async def list_team_incidents(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    monitor_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Incident]:
    """List incidents belonging to ``team_id``."""
    await get_team_for_member(session, team_id=team_id, user_id=actor_user_id)
    stmt = (
        select(Incident)
        .join(Monitor, Monitor.id == Incident.monitor_id)
        .where(Monitor.team_id == team_id)
    )
    if monitor_id is not None:
        stmt = stmt.where(Incident.monitor_id == monitor_id)
    stmt = stmt.order_by(Incident.started_at.desc()).limit(limit).offset(offset)
    return list((await session.scalars(stmt)).all())


async def get_team_incident(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    incident_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> Incident:
    """Retrieve an incident strictly scoped to ``team_id``."""
    await get_team_for_member(session, team_id=team_id, user_id=actor_user_id)
    stmt = (
        select(Incident)
        .join(Monitor, Monitor.id == Incident.monitor_id)
        .where(Incident.id == incident_id, Monitor.team_id == team_id)
    )
    incident = await session.scalar(stmt)
    if incident is None:
        raise NotFoundError("Incident not found.")
    return incident


async def acknowledge_incident(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    incident_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    now: datetime | None = None,
) -> Incident:
    """Idempotently acknowledge an open incident with row-level locking."""
    await get_team_for_member(
        session,
        team_id=team_id,
        user_id=actor_user_id,
        allowed_roles={TeamRole.OWNER, TeamRole.ADMIN},
    )
    stmt = (
        select(Incident)
        .join(Monitor, Monitor.id == Incident.monitor_id)
        .where(Incident.id == incident_id, Monitor.team_id == team_id)
        .with_for_update(of=Incident)
    )
    incident = await session.scalar(stmt)
    if incident is None:
        raise NotFoundError("Incident not found.")

    if incident.status == IncidentStatus.RESOLVED.value or incident.ended_at is not None:
        raise ConflictError("Resolved incidents cannot be acknowledged.")

    if incident.status == IncidentStatus.ACKNOWLEDGED.value:
        return incident

    incident.status = IncidentStatus.ACKNOWLEDGED.value
    incident.acknowledged_by = actor_user_id
    incident.acknowledged_at = now or datetime.now(UTC)
    await session.flush()
    return incident


async def get_incident_timeline(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    incident_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> tuple[Incident, list[Check]]:
    """Return an incident and surrounding persisted checks for evidence inspection."""
    incident = await get_team_incident(
        session,
        team_id=team_id,
        incident_id=incident_id,
        actor_user_id=actor_user_id,
    )
    window_start = incident.started_at - timedelta(minutes=15)
    window_end = (incident.ended_at or datetime.now(UTC)) + timedelta(minutes=5)
    checks_stmt = (
        select(Check)
        .where(
            Check.monitor_id == incident.monitor_id,
            Check.checked_at >= window_start,
            Check.checked_at <= window_end,
        )
        .order_by(Check.checked_at.asc())
        .limit(200)
    )
    checks = list((await session.scalars(checks_stmt)).all())
    return incident, checks
