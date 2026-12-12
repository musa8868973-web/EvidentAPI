"""Async team and membership service (FastAPI side only)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
)
from app.models.team import Team, TeamMember, TeamRole
from app.models.user import User


async def create_team(
    session: AsyncSession,
    *,
    owner: User,
    name: str,
    slug: str,
) -> Team:
    """Create a team and assign the creator as initial ``owner``."""
    existing = await session.scalar(select(Team.id).where(Team.slug == slug))
    if existing is not None:
        raise ConflictError("A team with this slug already exists.")

    team = Team(name=name, slug=slug)
    session.add(team)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise ConflictError("A team with this slug already exists.") from exc

    membership = TeamMember(team_id=team.id, user_id=owner.id, role=TeamRole.OWNER.value)
    session.add(membership)
    await session.flush()
    return team


async def list_user_teams(session: AsyncSession, *, user_id: uuid.UUID) -> list[Team]:
    """Return all teams where ``user_id`` is a member."""
    stmt = (
        select(Team)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .where(TeamMember.user_id == user_id)
        .order_by(Team.created_at.asc())
    )
    return list((await session.scalars(stmt)).all())


async def get_team_for_member(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    user_id: uuid.UUID,
    allowed_roles: set[TeamRole] | None = None,
) -> tuple[Team, TeamMember]:
    """Return ``(team, membership)`` or raise NotFoundError (isolation) / AuthorizationError."""
    stmt = (
        select(Team, TeamMember)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .where(Team.id == team_id, TeamMember.user_id == user_id)
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        raise NotFoundError("Team not found.")

    team, membership = row[0], row[1]
    if allowed_roles is not None and TeamRole(membership.role) not in allowed_roles:
        raise AuthorizationError("Insufficient team permissions.")
    return team, membership


async def list_team_members(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> list[tuple[TeamMember, str]]:
    """List members of a team for any authenticated member of that team."""
    await get_team_for_member(session, team_id=team_id, user_id=actor_user_id)
    stmt = (
        select(TeamMember, User.email)
        .join(User, User.id == TeamMember.user_id)
        .where(TeamMember.team_id == team_id)
        .order_by(TeamMember.created_at.asc())
    )
    return [(row[0], row[1]) for row in (await session.execute(stmt)).all()]


async def add_team_member(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    email: str,
    role: TeamRole,
) -> tuple[TeamMember, str]:
    """Add an existing active user to the team (owners: any role; admins: member/admin only)."""
    _, actor_member = await get_team_for_member(
        session,
        team_id=team_id,
        user_id=actor_user_id,
        allowed_roles={TeamRole.OWNER, TeamRole.ADMIN},
    )
    if TeamRole(actor_member.role) != TeamRole.OWNER and role == TeamRole.OWNER:
        raise AuthorizationError("Only team owners can assign the owner role.")

    target_user = await session.scalar(
        select(User).where(User.email == email.strip().lower(), User.is_active.is_(True))
    )
    if target_user is None:
        raise NotFoundError("User not found.")

    existing = await session.scalar(
        select(TeamMember.id).where(
            TeamMember.team_id == team_id,
            TeamMember.user_id == target_user.id,
        )
    )
    if existing is not None:
        raise ConflictError("User is already a member of this team.")

    member = TeamMember(team_id=team_id, user_id=target_user.id, role=role.value)
    session.add(member)
    await session.flush()
    return member, target_user.email


async def update_team_member_role(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    target_user_id: uuid.UUID,
    new_role: TeamRole,
) -> tuple[TeamMember, str]:
    """Update a team member's role, preventing demotion of the last owner."""
    _, actor_member = await get_team_for_member(
        session,
        team_id=team_id,
        user_id=actor_user_id,
        allowed_roles={TeamRole.OWNER, TeamRole.ADMIN},
    )
    actor_role = TeamRole(actor_member.role)

    row = (
        await session.execute(
            select(TeamMember, User.email)
            .join(User, User.id == TeamMember.user_id)
            .where(TeamMember.team_id == team_id, TeamMember.user_id == target_user_id)
            .with_for_update()
        )
    ).first()
    if row is None:
        raise NotFoundError("Team member not found.")

    target_member, target_email = row[0], row[1]
    current_role = TeamRole(target_member.role)

    if actor_role != TeamRole.OWNER:
        if current_role == TeamRole.OWNER or new_role == TeamRole.OWNER:
            raise AuthorizationError("Only team owners can modify owner roles.")

    if current_role == TeamRole.OWNER and new_role != TeamRole.OWNER:
        await _ensure_not_last_owner(session, team_id=team_id)

    target_member.role = new_role.value
    await session.flush()
    return target_member, target_email


async def remove_team_member(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    target_user_id: uuid.UUID,
) -> None:
    """Remove a team member, preventing removal of the last owner."""
    _, actor_member = await get_team_for_member(
        session,
        team_id=team_id,
        user_id=actor_user_id,
        allowed_roles={TeamRole.OWNER, TeamRole.ADMIN},
    )
    actor_role = TeamRole(actor_member.role)

    target_member = await session.scalar(
        select(TeamMember)
        .where(TeamMember.team_id == team_id, TeamMember.user_id == target_user_id)
        .with_for_update()
    )
    if target_member is None:
        raise NotFoundError("Team member not found.")

    if TeamRole(target_member.role) == TeamRole.OWNER:
        if actor_role != TeamRole.OWNER:
            raise AuthorizationError("Only team owners can remove an owner.")
        await _ensure_not_last_owner(session, team_id=team_id)

    await session.delete(target_member)
    await session.flush()


async def _ensure_not_last_owner(session: AsyncSession, *, team_id: uuid.UUID) -> None:
    """Lock owner rows and reject if there is only one owner remaining."""
    owner_ids = (
        await session.scalars(
            select(TeamMember.id)
            .where(TeamMember.team_id == team_id, TeamMember.role == TeamRole.OWNER.value)
            .with_for_update()
        )
    ).all()
    if len(owner_ids) <= 1:
        raise DomainValidationError("Cannot remove or demote the last owner of a team.")
