"""Alerting, webhook HMAC/SSRF, maintenance windows, and PDF report tests (Phase 3.2–3.5)."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_csrf_token, generate_session_token, hash_session_token
from app.domain.uptime import UptimeBreakdown
from app.models.alert import AlertChannelType
from app.models.monitor import Monitor
from app.models.team import Team, TeamMember, TeamRole
from app.models.user import AuthSession, User
from app.schemas.alert import AlertChannelCreateRequest
from app.schemas.maintenance import MaintenanceWindowCreateRequest
from app.services.report_service import REPORT_DISCLAIMER, render_sla_pdf
from app.workers.services.alert_delivery_service import sign_webhook_payload

ORIGIN_HEADER = {"Origin": "http://localhost:5173"}


def test_alert_channel_schema_blocks_http_and_ssrf_webhooks() -> None:
    with pytest.raises(ValidationError):
        AlertChannelCreateRequest(
            type=AlertChannelType.WEBHOOK,
            name="Bad HTTP",
            webhook_url="http://hooks.example.com/notify",
            webhook_secret="super-secret-signing-key",
        )
    with pytest.raises(ValidationError):
        AlertChannelCreateRequest(
            type=AlertChannelType.WEBHOOK,
            name="Bad SSRF",
            webhook_url="https://127.0.0.1/notify",
            webhook_secret="super-secret-signing-key",
        )
    ok = AlertChannelCreateRequest(
        type=AlertChannelType.WEBHOOK,
        name="Ops Webhook",
        webhook_url="https://hooks.example.com/notify",
        webhook_secret="super-secret-signing-key",
    )
    assert ok.webhook_url == "https://hooks.example.com/notify"


def test_webhook_hmac_signature_and_maintenance_schema() -> None:
    sig = sign_webhook_payload("secret-key", b'{"event":"opened"}')
    assert sig.startswith("sha256=")
    assert len(sig) == 71

    t0 = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    with pytest.raises(ValidationError):
        MaintenanceWindowCreateRequest(
            title="Invalid",
            starts_at=t0,
            ends_at=t0 - timedelta(minutes=1),
        )


def test_render_sla_pdf_produces_valid_pdf_with_sha256() -> None:
    t0 = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)
    t1 = datetime(2026, 12, 11, 0, 0, tzinfo=UTC)
    monitor = Monitor(
        team_id=generate_session_token(),  # type: ignore[arg-type]
        created_by=generate_session_token(),  # type: ignore[arg-type]
        name="Billing API",
        url="https://api.example.com/v1/billing",
        method="GET",
        expected_status_codes=[200],
        interval_seconds=60,
        timeout_ms=5000,
    )
    breakdown = UptimeBreakdown(
        period_start=t0,
        period_end=t1,
        report_timezone="UTC",
        total_period_seconds=864000,
        excluded_maintenance_seconds=3600,
        eligible_seconds=860400,
        observed_seconds=860400,
        uptime_seconds=860400,
        downtime_seconds=0,
        missing_seconds=0,
        uptime_pct=Decimal("100.000"),
        sla_target=Decimal("99.90"),
        sla_met=True,
        observed_check_count=14340,
        successful_check_count=14340,
        failed_check_count=0,
        incident_count=0,
        methodology="Observed availability = (uptime / observed) * 100.",
    )
    pdf_bytes = render_sla_pdf(
        team_name="Acme Corp",
        monitor=monitor,
        breakdown=breakdown,
        incidents=[],
        version=1,
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(hashlib.sha256(pdf_bytes).hexdigest()) == 64
    assert "provider-generated operational evidence" in REPORT_DISCLAIMER


@pytest.mark.db
async def test_maintenance_overlap_and_report_generation_download(
    app: FastAPI,
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    user = User(email="rep@example.com", password_hash="$argon2id$test")
    db_session.add(user)
    await db_session.flush()
    raw = generate_session_token()
    session = AuthSession(
        user_id=user.id,
        token_hash=hash_session_token(raw),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    team = Team(name="Report Team", slug="report-team")
    db_session.add_all([session, team])
    await db_session.flush()
    db_session.add(TeamMember(team_id=team.id, user_id=user.id, role=TeamRole.OWNER.value))
    monitor = Monitor(
        team_id=team.id,
        created_by=user.id,
        name="Report Monitor",
        url="https://api.example.com/health",
        method="GET",
        expected_status_codes=[200],
        interval_seconds=60,
        timeout_ms=5000,
    )
    db_session.add(monitor)
    await db_session.commit()

    settings = get_settings()
    csrf = create_csrf_token(settings.app_secret_key.get_secret_value(), session.id)
    client.cookies.set(settings.session_cookie_name, raw)
    client.cookies.set(settings.csrf_cookie_name, csrf)
    headers = {**ORIGIN_HEADER, "X-CSRF-Token": csrf}

    t0 = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    w1 = await client.post(
        f"/api/v1/teams/{team.id}/maintenance",
        json={
            "title": "DB Upgrade",
            "starts_at": t0.isoformat(),
            "ends_at": (t0 + timedelta(hours=1)).isoformat(),
        },
        headers=headers,
    )
    assert w1.status_code == 201

    # Overlapping window -> 409
    w_overlap = await client.post(
        f"/api/v1/teams/{team.id}/maintenance",
        json={
            "title": "Overlap",
            "starts_at": (t0 + timedelta(minutes=30)).isoformat(),
            "ends_at": (t0 + timedelta(hours=2)).isoformat(),
        },
        headers=headers,
    )
    assert w_overlap.status_code == 409

    # Generate PDF report (v1) and download it
    rep = await client.post(
        f"/api/v1/teams/{team.id}/monitors/{monitor.id}/reports",
        json={"preset": "monthly", "timezone": "UTC"},
        headers=headers,
    )
    assert rep.status_code == 201
    report_id = rep.json()["id"]
    assert rep.json()["version"] == 1

    dl = await client.get(f"/api/v1/teams/{team.id}/reports/{report_id}/download")
    assert dl.status_code == 200
    assert dl.headers["content-type"] == "application/pdf"
    assert dl.content.startswith(b"%PDF-")
    assert hashlib.sha256(dl.content).hexdigest() == dl.headers["x-report-sha256"]
