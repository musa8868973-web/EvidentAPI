"""Monitor CRUD, schema validation, encryption at rest, and RBAC tests (Module 1.5)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.encryption import KeyRing
from app.core.security import create_csrf_token, generate_session_token, hash_session_token
from app.db.base import Base
from app.models.monitor import Monitor
from app.models.team import Team, TeamMember, TeamRole
from app.models.user import AuthSession, User
from app.schemas.monitor import MonitorCreateRequest, MonitorRequestConfig
from app.services.monitor_service import monitor_request_config_aad

ORIGIN_HEADER = {"Origin": "http://localhost:5173"}


def test_monitor_model_registered_with_constraints() -> None:
    assert "monitors" in Base.metadata.tables
    table = Base.metadata.tables["monitors"]
    constraint_names = {c.name for c in table.constraints if c.name}
    assert "ck_monitors_interval_bounds" in constraint_names
    assert "ck_monitors_timeout_bounds" in constraint_names
    assert "ck_monitors_method_valid" in constraint_names


def test_monitor_create_schema_validates_bounds_and_url() -> None:
    req = MonitorCreateRequest(
        name="  Public API  ",
        url="https://api.example.com/health",
        method="get",
        expected_status_codes=[200, 204, 200],
        interval_seconds=60,
        timeout_ms=5000,
        sla_target=Decimal("99.95"),
        request_config=MonitorRequestConfig(headers={"Authorization": "Bearer secret"}),
    )
    assert req.name == "Public API"
    assert req.method == "GET"
    assert req.expected_status_codes == [200, 204]

    with pytest.raises(ValidationError):
        MonitorCreateRequest(
            name="Bad", url="ftp://example.com", interval_seconds=60, timeout_ms=5000
        )
    with pytest.raises(ValidationError):
        MonitorCreateRequest(
            name="Bad",
            url="https://user:pass@example.com",
            interval_seconds=60,
            timeout_ms=5000,
        )
    with pytest.raises(ValidationError):
        MonitorCreateRequest(
            name="Bad",
            url="http://127.0.0.1/health",
            interval_seconds=60,
            timeout_ms=5000,
        )
    with pytest.raises(ValidationError):
        MonitorCreateRequest(
            name="Bad",
            url="http://169.254.169.254/latest/meta-data/",
            interval_seconds=60,
            timeout_ms=5000,
        )
    with pytest.raises(ValidationError):
        MonitorCreateRequest(
            name="Bad", url="https://example.com", interval_seconds=59, timeout_ms=5000
        )
    with pytest.raises(ValidationError):
        MonitorCreateRequest(
            name="Bad", url="https://example.com", interval_seconds=301, timeout_ms=5000
        )
    with pytest.raises(ValidationError):
        MonitorCreateRequest(
            name="Bad", url="https://example.com", interval_seconds=60, timeout_ms=999
        )
    with pytest.raises(ValidationError):
        MonitorCreateRequest(
            name="Bad", url="https://example.com", interval_seconds=60, timeout_ms=30001
        )
    with pytest.raises(ValidationError):
        MonitorCreateRequest(
            name="Bad",
            url="https://example.com",
            expected_status_codes=[99],
            interval_seconds=60,
            timeout_ms=5000,
        )


async def _seed_user_session(
    db: AsyncSession, *, email: str
) -> tuple[User, dict[str, str], dict[str, str]]:
    user = User(email=email, password_hash="$argon2id$test")
    db.add(user)
    await db.flush()
    raw = generate_session_token()
    session = AuthSession(
        user_id=user.id,
        token_hash=hash_session_token(raw),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    db.add(session)
    await db.flush()
    settings = get_settings()
    csrf = create_csrf_token(settings.app_secret_key.get_secret_value(), session.id)
    return (
        user,
        {settings.session_cookie_name: raw, settings.csrf_cookie_name: csrf},
        {**ORIGIN_HEADER, "X-CSRF-Token": csrf},
    )


@pytest.mark.db
async def test_monitor_crud_encryption_rbac_and_isolation(
    app: FastAPI,
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    admin, admin_cookies, admin_headers = await _seed_user_session(
        db_session, email="m_admin@example.com"
    )
    member, member_cookies, member_headers = await _seed_user_session(
        db_session, email="m_member@example.com"
    )
    outsider, outsider_cookies, outsider_headers = await _seed_user_session(
        db_session, email="m_outsider@example.com"
    )
    team = Team(name="Monitor Team", slug="monitor-team")
    db_session.add(team)
    await db_session.flush()
    db_session.add_all(
        [
            TeamMember(team_id=team.id, user_id=admin.id, role=TeamRole.ADMIN.value),
            TeamMember(team_id=team.id, user_id=member.id, role=TeamRole.MEMBER.value),
        ]
    )
    await db_session.commit()

    # Admin creates a monitor with sensitive request_config
    client.cookies.clear()
    client.cookies.update(admin_cookies)
    create_res = await client.post(
        f"/api/v1/teams/{team.id}/monitors",
        json={
            "name": "Core API",
            "url": "https://api.example.com/v1/health",
            "method": "GET",
            "expected_status_codes": [200],
            "interval_seconds": 60,
            "timeout_ms": 5000,
            "request_config": {"headers": {"Authorization": "Bearer top-secret"}},
        },
        headers=admin_headers,
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["has_request_config"] is True
    assert "top-secret" not in create_res.text
    monitor_id = body["id"]

    # Verify DB stores encrypted ciphertext bound to monitor AAD
    monitor = await db_session.scalar(select(Monitor).where(Monitor.id == monitor_id))
    assert monitor is not None
    assert monitor.request_config_ciphertext is not None
    assert b"top-secret" not in monitor.request_config_ciphertext
    decrypted = KeyRing.from_settings().decrypt_json(
        monitor.request_config_ciphertext,
        associated_data=monitor_request_config_aad(monitor.id),
    )
    assert decrypted["headers"]["Authorization"] == "Bearer top-secret"

    # Member can list & get, but cannot create/update/deactivate
    client.cookies.clear()
    client.cookies.update(member_cookies)
    assert (await client.get(f"/api/v1/teams/{team.id}/monitors")).status_code == 200
    assert (await client.get(f"/api/v1/teams/{team.id}/monitors/{monitor_id}")).status_code == 200
    assert (
        await client.patch(
            f"/api/v1/teams/{team.id}/monitors/{monitor_id}",
            json={"interval_seconds": 120},
            headers=member_headers,
        )
    ).status_code == 403

    # Outsider gets 404
    client.cookies.clear()
    client.cookies.update(outsider_cookies)
    assert (await client.get(f"/api/v1/teams/{team.id}/monitors")).status_code == 404
    assert (await client.get(f"/api/v1/teams/{team.id}/monitors/{monitor_id}")).status_code == 404
    assert (
        await client.post(
            f"/api/v1/teams/{team.id}/monitors/{monitor_id}/deactivate",
            headers=outsider_headers,
        )
    ).status_code == 404

    # Admin updates & deactivates monitor
    client.cookies.clear()
    client.cookies.update(admin_cookies)
    patch_res = await client.patch(
        f"/api/v1/teams/{team.id}/monitors/{monitor_id}",
        json={"interval_seconds": 120, "timeout_ms": 15000},
        headers=admin_headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["interval_seconds"] == 120

    deact_res = await client.post(
        f"/api/v1/teams/{team.id}/monitors/{monitor_id}/deactivate",
        headers=admin_headers,
    )
    assert deact_res.status_code == 200
    assert deact_res.json()["active"] is False
