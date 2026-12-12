"""Async probe-agent authentication, leasing, and transactional outbox ingestion."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import KeyRing
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
)
from app.models.check import Check
from app.models.monitor import Monitor
from app.models.outbox import OutboxEvent, OutboxStatus
from app.models.probe import ProbeAgent, ProbeJob, ProbeJobStatus
from app.schemas.agent import AgentResultRequest, LeasedJobPayload
from app.services.monitor_service import monitor_request_config_aad

CLOCK_SKEW_WINDOW = timedelta(minutes=5)


def hash_agent_secret(token: str) -> bytes:
    """Return 32-byte SHA-256 digest of an agent or lease token."""
    return hashlib.sha256(token.encode("utf-8")).digest()


def parse_agent_bearer(authorization: str | None) -> tuple[uuid.UUID, str]:
    """Parse ``Bearer <agent_id>.<secret>`` header."""
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthenticationError("Agent authentication required.")
    raw = authorization.removeprefix("Bearer ").strip()
    if "." not in raw:
        raise AuthenticationError("Invalid agent credential format.")
    agent_id_str, secret = raw.split(".", 1)
    if not secret:
        raise AuthenticationError("Invalid agent credential format.")
    try:
        agent_id = uuid.UUID(agent_id_str)
    except ValueError as exc:
        raise AuthenticationError("Invalid agent credential format.") from exc
    return agent_id, raw


async def authenticate_agent(
    session: AsyncSession,
    *,
    authorization: str | None,
) -> ProbeAgent:
    """Authenticate an active ProbeAgent using constant-time SHA-256 digest comparison."""
    agent_id, full_token = parse_agent_bearer(authorization)
    agent = await session.scalar(
        select(ProbeAgent).where(ProbeAgent.id == agent_id, ProbeAgent.active.is_(True))
    )
    if agent is None:
        raise AuthenticationError("Invalid or inactive probe agent.")
    candidate_digest = hash_agent_secret(full_token)
    if not hmac.compare_digest(candidate_digest, agent.token_hash):
        raise AuthenticationError("Invalid or inactive probe agent.")
    return agent


async def lease_jobs_for_agent(
    session: AsyncSession,
    *,
    agent: ProbeAgent,
    max_jobs: int,
    lease_seconds: int,
    keyring: KeyRing,
    now: datetime,
) -> list[LeasedJobPayload]:
    """Lease up to ``max_jobs`` pending jobs in ``agent.region`` using ``SKIP LOCKED``."""
    stmt = (
        select(ProbeJob, Monitor)
        .join(Monitor, Monitor.id == ProbeJob.monitor_id)
        .where(
            ProbeJob.region == agent.region,
            ProbeJob.status == ProbeJobStatus.PENDING.value,
            Monitor.active.is_(True),
        )
        .order_by(ProbeJob.scheduled_at.asc())
        .limit(max_jobs)
        .with_for_update(of=ProbeJob, skip_locked=True)
    )
    rows = (await session.execute(stmt)).all()
    leased: list[LeasedJobPayload] = []
    lease_expires_at = now + timedelta(seconds=lease_seconds)

    for job, monitor in rows:
        raw_lease_token = secrets.token_urlsafe(32)
        job.status = ProbeJobStatus.LEASED.value
        job.agent_id = agent.id
        job.attempts += 1
        job.lease_expires_at = lease_expires_at
        job.lease_token_hash = hash_agent_secret(raw_lease_token)

        req_config = None
        if monitor.request_config_ciphertext is not None:
            req_config = keyring.decrypt_json(
                monitor.request_config_ciphertext,
                associated_data=monitor_request_config_aad(monitor.id),
            )

        leased.append(
            LeasedJobPayload(
                job_id=job.id,
                monitor_id=monitor.id,
                url=monitor.url,
                method=monitor.method,
                expected_status_codes=list(monitor.expected_status_codes),
                timeout_ms=monitor.timeout_ms,
                scheduled_at=job.scheduled_at,
                lease_expires_at=lease_expires_at,
                lease_token=raw_lease_token,
                request_config=req_config,
            )
        )

    await session.flush()
    return leased


def _matches_existing_check(existing: Check, payload: AgentResultRequest) -> bool:
    return (
        existing.checked_at == payload.checked_at
        and existing.status_code == payload.status_code
        and existing.response_ms == payload.response_ms
        and existing.success == payload.success
        and existing.error_code == payload.error_code
        and existing.error_message == payload.error_message
    )


async def submit_job_result(
    session: AsyncSession,
    *,
    agent: ProbeAgent,
    job_id: uuid.UUID,
    payload: AgentResultRequest,
    now: datetime,
) -> tuple[Check, bool]:
    """Validate lease and persist Check + job completion + OutboxEvent atomically."""
    if payload.checked_at.tzinfo is None:
        raise DomainValidationError("checked_at must be timezone-aware.")
    if abs(now - payload.checked_at) > CLOCK_SKEW_WINDOW:
        raise DomainValidationError("checked_at is outside allowed server clock-skew window.")

    job = await session.scalar(
        select(ProbeJob).where(ProbeJob.id == job_id).with_for_update()
    )
    if job is None:
        raise NotFoundError("Probe job not found.")
    if job.agent_id != agent.id:
        raise AuthorizationError("Probe job is not assigned to this agent.")

    existing_check = await session.scalar(select(Check).where(Check.probe_job_id == job.id))
    if existing_check is not None:
        if _matches_existing_check(existing_check, payload):
            return existing_check, True
        raise ConflictError("Conflicting result already recorded for this probe job.")

    if job.status != ProbeJobStatus.LEASED.value or job.lease_token_hash is None:
        raise ConflictError("Probe job is not currently leased.")
    if job.lease_expires_at is None or job.lease_expires_at < now:
        raise AuthorizationError("Probe job lease has expired.")
    if not hmac.compare_digest(hash_agent_secret(payload.lease_token), job.lease_token_hash):
        raise AuthorizationError("Invalid lease token.")

    check = Check(
        id=uuid.uuid4(),
        monitor_id=job.monitor_id,
        probe_job_id=job.id,
        agent_id=agent.id,
        region=job.region,
        checked_at=payload.checked_at,
        received_at=now,
        status_code=payload.status_code,
        response_ms=payload.response_ms,
        success=payload.success,
        error_code=payload.error_code,
        error_message=payload.error_message,
    )
    session.add(check)

    job.status = ProbeJobStatus.COMPLETED.value
    job.completed_at = now
    job.lease_token_hash = None
    job.lease_expires_at = None

    outbox = OutboxEvent(
        event_type="check.recorded",
        aggregate_type="check",
        aggregate_id=check.id,
        monitor_id=job.monitor_id,
        dedupe_key=f"check.recorded:{check.id}",
        payload={"check_id": str(check.id), "monitor_id": str(job.monitor_id)},
        status=OutboxStatus.PENDING.value,
        available_at=now,
    )
    session.add(outbox)
    await session.flush()
    return check, False


async def record_heartbeat(
    session: AsyncSession,
    *,
    agent: ProbeAgent,
    now: datetime | None = None,
) -> ProbeAgent:
    """Update agent ``last_seen_at`` timestamp."""
    agent.last_seen_at = now or datetime.now(UTC)
    await session.flush()
    return agent
