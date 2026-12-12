"""Teams, membership, RBAC, last-owner protection, and cross-team isolation tests (Module 1.3)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_csrf_token, generate_session_token, hash_session_token
from app.models.team import TeamRole
from app.models.user import AuthSession, User
from app.schemas.team import TeamCreateRequest

ORIGIN_HEADER = {"Origin": "http://localhost:5173"}


def test_team_create_schema_validates_slug_and_strips_name() -> None:
    req = TeamCreateRequest(name="  Acme API  ", slug="Acme-API-1")
    assert req.name == "Acme API"
    assert req.slug == "acme-api-1"

    with pytest.raises(ValidationError):
        TeamCreateRequest(name="   ", slug="valid-slug")
    with pytest.raises(ValidationError):
        TeamCreateRequest(name="Acme", slug="bad_slug!")
    with pytest.raises(ValidationError):
        TeamCreateRequest(name="Acme", slug="-leading-hyphen")


async def _create_user_with_session(
    db: AsyncSession,
    *,
    email: str,
) -> tuple[User, dict[str, str], dict[str, str]]:
    user = User(email=email, password_hash="$argon2id$test")
    db.add(user)
    await db.flush()
    raw_token = generate_session_token()
    session = AuthSession(
        user_id=user.id,
        token_hash=hash_session_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    db.add(session)
    await db.flush()
    settings = get_settings()
    csrf = create_csrf_token(settings.app_secret_key.get_secret_value(), session.id)
    cookies = {
        settings.session_cookie_name: raw_token,
        settings.csrf_cookie_name: csrf,
    }
    headers = {**ORIGIN_HEADER, "X-CSRF-Token": csrf}
    return user, cookies, headers


@pytest.mark.db
async def test_team_creation_rbac_last_owner_and_cross_team_isolation(
    app: FastAPI,
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    owner, owner_cookies, owner_headers = await _create_user_with_session(
        db_session, email="owner@example.com"
    )
    admin, admin_cookies, admin_headers = await _create_user_with_session(
        db_session, email="admin@example.com"
    )
    member, member_cookies, member_headers = await _create_user_with_session(
        db_session, email="member@example.com"
    )
    outsider, outsider_cookies, outsider_headers = await _create_user_with_session(
        db_session, email="outsider@example.com"
    )
    await db_session.commit()

    # Owner creates team
    client.cookies.clear()
    client.cookies.update(owner_cookies)
    create_res = await client.post(
        "/api/v1/teams",
        json={"name": "Acme Corp", "slug": "acme-corp"},
        headers=owner_headers,
    )
    assert create_res.status_code == 201
    team_id = create_res.json()["id"]

    # Duplicate slug -> 409
    dup_res = await client.post(
        "/api/v1/teams",
        json={"name": "Acme Two", "slug": "acme-corp"},
        headers=owner_headers,
    )
    assert dup_res.status_code == 409

    # Owner adds admin and member
    add_admin = await client.post(
        f"/api/v1/teams/{team_id}/members",
        json={"email": "admin@example.com", "role": TeamRole.ADMIN.value},
        headers=owner_headers,
    )
    assert add_admin.status_code == 201

    add_member = await client.post(
        f"/api/v1/teams/{team_id}/members",
        json={"email": "member@example.com", "role": TeamRole.MEMBER.value},
        headers=owner_headers,
    )
    assert add_member.status_code == 201

    # Last owner cannot be demoted or removed
    demote_last = await client.patch(
        f"/api/v1/teams/{team_id}/members/{owner.id}",
        json={"role": TeamRole.ADMIN.value},
        headers=owner_headers,
    )
    assert demote_last.status_code == 422

    remove_last = await client.delete(
        f"/api/v1/teams/{team_id}/members/{owner.id}",
        headers=owner_headers,
    )
    assert remove_last.status_code == 422

    # Admin cannot add an owner or demote/remove an owner
    client.cookies.clear()
    client.cookies.update(admin_cookies)
    admin_add_owner = await client.post(
        f"/api/v1/teams/{team_id}/members",
        json={"email": "outsider@example.com", "role": TeamRole.OWNER.value},
        headers=admin_headers,
    )
    assert admin_add_owner.status_code == 403

    admin_demote_owner = await client.patch(
        f"/api/v1/teams/{team_id}/members/{owner.id}",
        json={"role": TeamRole.MEMBER.value},
        headers=admin_headers,
    )
    assert admin_demote_owner.status_code == 403

    # Member can read team & members, but cannot add/update/remove
    client.cookies.clear()
    client.cookies.update(member_cookies)
    assert (await client.get(f"/api/v1/teams/{team_id}")).status_code == 200
    assert (await client.get(f"/api/v1/teams/{team_id}/members")).status_code == 200
    assert (
        await client.post(
            f"/api/v1/teams/{team_id}/members",
            json={"email": "outsider@example.com", "role": TeamRole.MEMBER.value},
            headers=member_headers,
        )
    ).status_code == 403

    # Outsider cannot see team, list it, or mutate it -> strict 404 isolation
    client.cookies.clear()
    client.cookies.update(outsider_cookies)
    assert (await client.get("/api/v1/teams")).json() == []
    assert (await client.get(f"/api/v1/teams/{team_id}")).status_code == 404
    assert (await client.get(f"/api/v1/teams/{team_id}/members")).status_code == 404
    assert (
        await client.delete(
            f"/api/v1/teams/{team_id}/members/{member.id}",
            headers=outsider_headers,
        )
    ).status_code == 404

    # Promote admin to second owner, then first owner can step down
    client.cookies.clear()
    client.cookies.update(owner_cookies)
    promote = await client.patch(
        f"/api/v1/teams/{team_id}/members/{admin.id}",
        json={"role": TeamRole.OWNER.value},
        headers=owner_headers,
    )
    assert promote.status_code == 200

    step_down = await client.patch(
        f"/api/v1/teams/{team_id}/members/{owner.id}",
        json={"role": TeamRole.ADMIN.value},
        headers=owner_headers,
    )
    assert step_down.status_code == 200
    assert uuid.UUID(str(outsider.id))
