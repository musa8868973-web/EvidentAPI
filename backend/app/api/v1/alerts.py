"""Team-scoped alert channels, rules, and delivery log routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user, require_csrf
from app.core.config import Settings, get_settings
from app.core.encryption import KeyRing
from app.db.dependencies import get_db_session
from app.models.alert import AlertChannel, AlertEvent, AlertRule
from app.models.user import AuthSession, User
from app.schemas.alert import (
    AlertChannelCreateRequest,
    AlertChannelResponse,
    AlertEventResponse,
    AlertRuleCreateRequest,
    AlertRuleResponse,
)
from app.services import alert_service

router = APIRouter(prefix="/teams/{team_id}/alerts", tags=["alerts"])


@router.post(
    "/channels",
    response_model=AlertChannelResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_channel(
    team_id: uuid.UUID,
    payload: AlertChannelCreateRequest,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AlertChannel:
    _, user = session_and_user
    channel = await alert_service.create_alert_channel(
        db,
        team_id=team_id,
        actor_user_id=user.id,
        payload=payload,
        keyring=KeyRing.from_settings(settings),
    )
    await db.commit()
    return channel


@router.get("/channels", response_model=list[AlertChannelResponse], status_code=status.HTTP_200_OK)
async def list_channels(
    team_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[AlertChannel]:
    return await alert_service.list_alert_channels(db, team_id=team_id, actor_user_id=user.id)


@router.post("/rules", response_model=AlertRuleResponse, status_code=status.HTTP_201_CREATED)
async def create_rule(
    team_id: uuid.UUID,
    payload: AlertRuleCreateRequest,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> AlertRule:
    _, user = session_and_user
    rule = await alert_service.create_alert_rule(
        db,
        team_id=team_id,
        actor_user_id=user.id,
        payload=payload,
    )
    await db.commit()
    return rule


@router.get("/rules", response_model=list[AlertRuleResponse], status_code=status.HTTP_200_OK)
async def list_rules(
    team_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[AlertRule]:
    return await alert_service.list_alert_rules(db, team_id=team_id, actor_user_id=user.id)


@router.get(
    "/deliveries",
    response_model=list[AlertEventResponse],
    status_code=status.HTTP_200_OK,
)
async def list_deliveries(
    team_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AlertEvent]:
    return await alert_service.list_alert_deliveries(
        db,
        team_id=team_id,
        actor_user_id=user.id,
        limit=limit,
        offset=offset,
    )
