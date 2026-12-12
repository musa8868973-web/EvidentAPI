"""Team-scoped monitor CRUD routes (README section 14)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user, require_csrf
from app.core.config import Settings, get_settings
from app.core.encryption import KeyRing
from app.db.dependencies import get_db_session
from app.models.monitor import Monitor
from app.models.user import AuthSession, User
from app.schemas.monitor import MonitorCreateRequest, MonitorResponse, MonitorUpdateRequest
from app.services import monitor_service

router = APIRouter(prefix="/teams/{team_id}/monitors", tags=["monitors"])


def _to_response(monitor: Monitor) -> MonitorResponse:
    return MonitorResponse(
        id=monitor.id,
        team_id=monitor.team_id,
        created_by=monitor.created_by,
        name=monitor.name,
        url=monitor.url,
        method=monitor.method,
        has_request_config=monitor.request_config_ciphertext is not None,
        expected_status_codes=list(monitor.expected_status_codes),
        interval_seconds=monitor.interval_seconds,
        timeout_ms=monitor.timeout_ms,
        sla_target=monitor.sla_target,
        active=monitor.active,
        next_run_at=monitor.next_run_at,
        created_at=monitor.created_at,
        updated_at=monitor.updated_at,
    )


@router.post("", response_model=MonitorResponse, status_code=status.HTTP_201_CREATED)
async def create_monitor(
    team_id: uuid.UUID,
    payload: MonitorCreateRequest,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MonitorResponse:
    _, user = session_and_user
    keyring = KeyRing.from_settings(settings)
    monitor = await monitor_service.create_monitor(
        db,
        team_id=team_id,
        actor_user_id=user.id,
        payload=payload,
        keyring=keyring,
    )
    await db.commit()
    return _to_response(monitor)


@router.get("", response_model=list[MonitorResponse], status_code=status.HTTP_200_OK)
async def list_monitors(
    team_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[MonitorResponse]:
    monitors = await monitor_service.list_monitors(db, team_id=team_id, actor_user_id=user.id)
    return [_to_response(m) for m in monitors]


@router.get("/{monitor_id}", response_model=MonitorResponse, status_code=status.HTTP_200_OK)
async def get_monitor(
    team_id: uuid.UUID,
    monitor_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> MonitorResponse:
    monitor = await monitor_service.get_monitor(
        db,
        team_id=team_id,
        monitor_id=monitor_id,
        actor_user_id=user.id,
    )
    return _to_response(monitor)


@router.patch("/{monitor_id}", response_model=MonitorResponse, status_code=status.HTTP_200_OK)
async def update_monitor(
    team_id: uuid.UUID,
    monitor_id: uuid.UUID,
    payload: MonitorUpdateRequest,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MonitorResponse:
    _, user = session_and_user
    keyring = KeyRing.from_settings(settings)
    monitor = await monitor_service.update_monitor(
        db,
        team_id=team_id,
        monitor_id=monitor_id,
        actor_user_id=user.id,
        payload=payload,
        keyring=keyring,
    )
    await db.commit()
    return _to_response(monitor)


@router.post(
    "/{monitor_id}/deactivate",
    response_model=MonitorResponse,
    status_code=status.HTTP_200_OK,
)
async def deactivate_monitor(
    team_id: uuid.UUID,
    monitor_id: uuid.UUID,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> MonitorResponse:
    _, user = session_and_user
    monitor = await monitor_service.deactivate_monitor(
        db,
        team_id=team_id,
        monitor_id=monitor_id,
        actor_user_id=user.id,
    )
    await db.commit()
    return _to_response(monitor)
