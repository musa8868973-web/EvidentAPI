"""Team-scoped incident routes (README section 14)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user, require_csrf
from app.db.dependencies import get_db_session
from app.models.incident import Incident
from app.models.user import AuthSession, User
from app.schemas.incident import (
    IncidentCheckTimelineItem,
    IncidentResponse,
    IncidentTimelineResponse,
)
from app.services import incident_service

router = APIRouter(prefix="/teams/{team_id}/incidents", tags=["incidents"])


@router.get("", response_model=list[IncidentResponse], status_code=status.HTTP_200_OK)
async def list_incidents(
    team_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    monitor_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Incident]:
    return await incident_service.list_team_incidents(
        db,
        team_id=team_id,
        actor_user_id=user.id,
        monitor_id=monitor_id,
        limit=limit,
        offset=offset,
    )


@router.get("/{incident_id}", response_model=IncidentResponse, status_code=status.HTTP_200_OK)
async def get_incident(
    team_id: uuid.UUID,
    incident_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> Incident:
    return await incident_service.get_team_incident(
        db,
        team_id=team_id,
        incident_id=incident_id,
        actor_user_id=user.id,
    )


@router.post(
    "/{incident_id}/acknowledge",
    response_model=IncidentResponse,
    status_code=status.HTTP_200_OK,
)
async def acknowledge_incident(
    team_id: uuid.UUID,
    incident_id: uuid.UUID,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> Incident:
    _, user = session_and_user
    incident = await incident_service.acknowledge_incident(
        db,
        team_id=team_id,
        incident_id=incident_id,
        actor_user_id=user.id,
    )
    await db.commit()
    return incident


@router.get(
    "/{incident_id}/timeline",
    response_model=IncidentTimelineResponse,
    status_code=status.HTTP_200_OK,
)
async def incident_timeline(
    team_id: uuid.UUID,
    incident_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> IncidentTimelineResponse:
    incident, checks = await incident_service.get_incident_timeline(
        db,
        team_id=team_id,
        incident_id=incident_id,
        actor_user_id=user.id,
    )
    return IncidentTimelineResponse(
        incident=IncidentResponse.model_validate(incident),
        checks=[IncidentCheckTimelineItem.model_validate(c) for c in checks],
    )
