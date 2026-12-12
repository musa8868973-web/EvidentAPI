"""Async monitor CRUD service (FastAPI side only)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import KeyRing
from app.core.exceptions import NotFoundError
from app.models.monitor import Monitor
from app.models.team import TeamRole
from app.schemas.monitor import MonitorCreateRequest, MonitorRequestConfig, MonitorUpdateRequest
from app.services.team_service import get_team_for_member


def monitor_request_config_aad(monitor_id: uuid.UUID) -> bytes:
    """Return canonical AAD binding encrypted request_config to its monitor record."""
    return f"monitor:{monitor_id}:request_config".encode()


def _encrypt_request_config(
    *,
    monitor_id: uuid.UUID,
    config: MonitorRequestConfig,
    keyring: KeyRing,
) -> bytes:
    return keyring.encrypt_json(
        config.model_dump(mode="json"),
        associated_data=monitor_request_config_aad(monitor_id),
    )


async def create_monitor(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    payload: MonitorCreateRequest,
    keyring: KeyRing,
) -> Monitor:
    """Create a monitor for ``team_id``. Requires owner or admin role. Does not execute probes."""
    await get_team_for_member(
        session,
        team_id=team_id,
        user_id=actor_user_id,
        allowed_roles={TeamRole.OWNER, TeamRole.ADMIN},
    )
    monitor_id = uuid.uuid4()
    ciphertext: bytes | None = None
    if payload.request_config is not None:
        ciphertext = _encrypt_request_config(
            monitor_id=monitor_id,
            config=payload.request_config,
            keyring=keyring,
        )

    monitor = Monitor(
        id=monitor_id,
        team_id=team_id,
        created_by=actor_user_id,
        name=payload.name,
        url=payload.url,
        method=payload.method,
        request_config_ciphertext=ciphertext,
        expected_status_codes=payload.expected_status_codes,
        interval_seconds=payload.interval_seconds,
        timeout_ms=payload.timeout_ms,
        sla_target=payload.sla_target,
        active=True,
        next_run_at=None,
    )
    session.add(monitor)
    await session.flush()
    return monitor


async def list_monitors(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> list[Monitor]:
    """List monitors belonging to ``team_id`` for any authenticated team member."""
    await get_team_for_member(session, team_id=team_id, user_id=actor_user_id)
    stmt = (
        select(Monitor)
        .where(Monitor.team_id == team_id)
        .order_by(Monitor.created_at.asc())
    )
    return list((await session.scalars(stmt)).all())


async def get_monitor(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    monitor_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> Monitor:
    """Retrieve one monitor scoped strictly to ``team_id``."""
    await get_team_for_member(session, team_id=team_id, user_id=actor_user_id)
    monitor = await session.scalar(
        select(Monitor).where(Monitor.id == monitor_id, Monitor.team_id == team_id)
    )
    if monitor is None:
        raise NotFoundError("Monitor not found.")
    return monitor


async def update_monitor(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    monitor_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    payload: MonitorUpdateRequest,
    keyring: KeyRing,
) -> Monitor:
    """Update a monitor in ``team_id``. Requires owner or admin role."""
    await get_team_for_member(
        session,
        team_id=team_id,
        user_id=actor_user_id,
        allowed_roles={TeamRole.OWNER, TeamRole.ADMIN},
    )
    monitor = await session.scalar(
        select(Monitor).where(Monitor.id == monitor_id, Monitor.team_id == team_id)
    )
    if monitor is None:
        raise NotFoundError("Monitor not found.")

    if payload.name is not None:
        monitor.name = payload.name
    if payload.url is not None:
        monitor.url = payload.url
    if payload.method is not None:
        monitor.method = payload.method
    if payload.expected_status_codes is not None:
        monitor.expected_status_codes = payload.expected_status_codes
    if payload.interval_seconds is not None:
        monitor.interval_seconds = payload.interval_seconds
    if payload.timeout_ms is not None:
        monitor.timeout_ms = payload.timeout_ms
    if payload.sla_target is not None:
        monitor.sla_target = payload.sla_target
    if payload.active is not None:
        monitor.active = payload.active
        if not payload.active:
            monitor.next_run_at = None
    if payload.request_config is not None:
        monitor.request_config_ciphertext = _encrypt_request_config(
            monitor_id=monitor.id,
            config=payload.request_config,
            keyring=keyring,
        )

    await session.flush()
    await session.refresh(monitor, attribute_names=["updated_at"])
    return monitor


async def deactivate_monitor(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    monitor_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> Monitor:
    """Deactivate a monitor without deleting historical evidence."""
    await get_team_for_member(
        session,
        team_id=team_id,
        user_id=actor_user_id,
        allowed_roles={TeamRole.OWNER, TeamRole.ADMIN},
    )
    monitor = await session.scalar(
        select(Monitor).where(Monitor.id == monitor_id, Monitor.team_id == team_id)
    )
    if monitor is None:
        raise NotFoundError("Monitor not found.")
    monitor.active = False
    monitor.next_run_at = None
    await session.flush()
    await session.refresh(monitor, attribute_names=["updated_at"])
    return monitor
