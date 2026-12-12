"""Async team-scoped alert channel, rule, and delivery-log service."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import KeyRing
from app.core.exceptions import NotFoundError
from app.models.alert import AlertChannel, AlertChannelType, AlertEvent, AlertRule
from app.models.incident import Incident
from app.models.monitor import Monitor
from app.models.team import TeamRole
from app.schemas.alert import AlertChannelCreateRequest, AlertRuleCreateRequest
from app.services.team_service import get_team_for_member


def alert_channel_aad(channel_id: uuid.UUID) -> bytes:
    """Return canonical AAD binding encrypted alert channel config to its record."""
    return f"alert_channel:{channel_id}:config".encode()


async def create_alert_channel(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    payload: AlertChannelCreateRequest,
    keyring: KeyRing,
) -> AlertChannel:
    """Create an encrypted email or HTTPS webhook alert channel."""
    await get_team_for_member(
        session,
        team_id=team_id,
        user_id=actor_user_id,
        allowed_roles={TeamRole.OWNER, TeamRole.ADMIN},
    )
    channel_id = uuid.uuid4()
    if payload.type == AlertChannelType.EMAIL:
        secret_cfg = {"email": payload.email}
    else:
        secret_cfg = {
            "webhook_url": payload.webhook_url,
            "webhook_secret": payload.webhook_secret,
        }

    ciphertext = keyring.encrypt_json(secret_cfg, associated_data=alert_channel_aad(channel_id))
    channel = AlertChannel(
        id=channel_id,
        team_id=team_id,
        type=payload.type.value,
        name=payload.name,
        config_ciphertext=ciphertext,
        active=True,
    )
    session.add(channel)
    await session.flush()
    return channel


async def list_alert_channels(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> list[AlertChannel]:
    await get_team_for_member(session, team_id=team_id, user_id=actor_user_id)
    stmt = (
        select(AlertChannel)
        .where(AlertChannel.team_id == team_id)
        .order_by(AlertChannel.created_at.asc())
    )
    return list((await session.scalars(stmt)).all())


async def create_alert_rule(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    payload: AlertRuleCreateRequest,
) -> AlertRule:
    """Create a team-scoped alert rule linking a monitor (or all monitors) to a channel."""
    await get_team_for_member(
        session,
        team_id=team_id,
        user_id=actor_user_id,
        allowed_roles={TeamRole.OWNER, TeamRole.ADMIN},
    )
    channel = await session.scalar(
        select(AlertChannel).where(
            AlertChannel.id == payload.alert_channel_id,
            AlertChannel.team_id == team_id,
        )
    )
    if channel is None:
        raise NotFoundError("Alert channel not found.")

    if payload.monitor_id is not None:
        monitor = await session.scalar(
            select(Monitor).where(
                Monitor.id == payload.monitor_id,
                Monitor.team_id == team_id,
            )
        )
        if monitor is None:
            raise NotFoundError("Monitor not found.")

    rule = AlertRule(
        team_id=team_id,
        monitor_id=payload.monitor_id,
        alert_channel_id=payload.alert_channel_id,
        cooldown_seconds=payload.cooldown_seconds,
        notify_on_open=payload.notify_on_open,
        notify_on_resolve=payload.notify_on_resolve,
        active=True,
    )
    session.add(rule)
    await session.flush()
    return rule


async def list_alert_rules(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> list[AlertRule]:
    await get_team_for_member(session, team_id=team_id, user_id=actor_user_id)
    stmt = (
        select(AlertRule)
        .where(AlertRule.team_id == team_id)
        .order_by(AlertRule.created_at.asc())
    )
    return list((await session.scalars(stmt)).all())


async def list_alert_deliveries(
    session: AsyncSession,
    *,
    team_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> list[AlertEvent]:
    await get_team_for_member(session, team_id=team_id, user_id=actor_user_id)
    stmt = (
        select(AlertEvent)
        .join(Incident, Incident.id == AlertEvent.incident_id)
        .join(Monitor, Monitor.id == Incident.monitor_id)
        .where(Monitor.team_id == team_id)
        .order_by(AlertEvent.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list((await session.scalars(stmt)).all())
