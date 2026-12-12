"""Team and membership routes (README section 14)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user, require_csrf
from app.db.dependencies import get_db_session
from app.models.team import Team, TeamRole
from app.models.user import AuthSession, User
from app.schemas.team import (
    TeamCreateRequest,
    TeamMemberAddRequest,
    TeamMemberResponse,
    TeamMemberUpdateRequest,
    TeamResponse,
)
from app.services import team_service

router = APIRouter(prefix="/teams", tags=["teams"])


@router.post("", response_model=TeamResponse, status_code=status.HTTP_201_CREATED)
async def create_team(
    payload: TeamCreateRequest,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> Team:
    _, user = session_and_user
    team = await team_service.create_team(db, owner=user, name=payload.name, slug=payload.slug)
    await db.commit()
    return team


@router.get("", response_model=list[TeamResponse], status_code=status.HTTP_200_OK)
async def list_teams(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[Team]:
    return await team_service.list_user_teams(db, user_id=user.id)


@router.get("/{team_id}", response_model=TeamResponse, status_code=status.HTTP_200_OK)
async def get_team(
    team_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> Team:
    team, _ = await team_service.get_team_for_member(db, team_id=team_id, user_id=user.id)
    return team


@router.get(
    "/{team_id}/members",
    response_model=list[TeamMemberResponse],
    status_code=status.HTTP_200_OK,
)
async def list_members(
    team_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[TeamMemberResponse]:
    rows = await team_service.list_team_members(db, team_id=team_id, actor_user_id=user.id)
    return [
        TeamMemberResponse(
            id=member.id,
            team_id=member.team_id,
            user_id=member.user_id,
            email=email,
            role=TeamRole(member.role),
            created_at=member.created_at,
        )
        for member, email in rows
    ]


@router.post(
    "/{team_id}/members",
    response_model=TeamMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_member(
    team_id: uuid.UUID,
    payload: TeamMemberAddRequest,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> TeamMemberResponse:
    _, user = session_and_user
    member, email = await team_service.add_team_member(
        db,
        team_id=team_id,
        actor_user_id=user.id,
        email=payload.email,
        role=payload.role,
    )
    await db.commit()
    return TeamMemberResponse(
        id=member.id,
        team_id=member.team_id,
        user_id=member.user_id,
        email=email,
        role=TeamRole(member.role),
        created_at=member.created_at,
    )


@router.patch(
    "/{team_id}/members/{user_id}",
    response_model=TeamMemberResponse,
    status_code=status.HTTP_200_OK,
)
async def update_member_role(
    team_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: TeamMemberUpdateRequest,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> TeamMemberResponse:
    _, actor = session_and_user
    member, email = await team_service.update_team_member_role(
        db,
        team_id=team_id,
        actor_user_id=actor.id,
        target_user_id=user_id,
        new_role=payload.role,
    )
    await db.commit()
    return TeamMemberResponse(
        id=member.id,
        team_id=member.team_id,
        user_id=member.user_id,
        email=email,
        role=TeamRole(member.role),
        created_at=member.created_at,
    )


@router.delete("/{team_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    team_id: uuid.UUID,
    user_id: uuid.UUID,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> Response:
    _, actor = session_and_user
    await team_service.remove_team_member(
        db,
        team_id=team_id,
        actor_user_id=actor.id,
        target_user_id=user_id,
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
