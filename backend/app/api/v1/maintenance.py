"""Team-scoped maintenance window routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user, require_csrf
from app.db.dependencies import get_db_session
from app.models.maintenance import MaintenanceWindow
from app.models.user import AuthSession, User
from app.schemas.maintenance import MaintenanceWindowCreateRequest, MaintenanceWindowResponse
from app.services import maintenance_service

router = APIRouter(prefix="/teams/{team_id}/maintenance", tags=["maintenance"])


@router.post("", response_model=MaintenanceWindowResponse, status_code=status.HTTP_201_CREATED)
async def create_window(
    team_id: uuid.UUID,
    payload: MaintenanceWindowCreateRequest,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> MaintenanceWindow:
    _, user = session_and_user
    window = await maintenance_service.create_maintenance_window(
        db,
        team_id=team_id,
        actor_user_id=user.id,
        payload=payload,
    )
    await db.commit()
    return window


@router.get("", response_model=list[MaintenanceWindowResponse], status_code=status.HTTP_200_OK)
async def list_windows(
    team_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[MaintenanceWindow]:
    return await maintenance_service.list_maintenance_windows(
        db, team_id=team_id, actor_user_id=user.id
    )


@router.post(
    "/{window_id}/cancel",
    response_model=MaintenanceWindowResponse,
    status_code=status.HTTP_200_OK,
)
async def cancel_window(
    team_id: uuid.UUID,
    window_id: uuid.UUID,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> MaintenanceWindow:
    _, user = session_and_user
    window = await maintenance_service.cancel_maintenance_window(
        db,
        team_id=team_id,
        window_id=window_id,
        actor_user_id=user.id,
    )
    await db.commit()
    return window
