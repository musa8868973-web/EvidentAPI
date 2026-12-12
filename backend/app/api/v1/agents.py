"""Authenticated HTTPS endpoints for pull-based probe agents."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.encryption import KeyRing
from app.db.dependencies import get_db_session
from app.models.probe import ProbeAgent
from app.schemas.agent import (
    AgentHeartbeatRequest,
    AgentHeartbeatResponse,
    AgentLeaseRequest,
    AgentLeaseResponse,
    AgentResultRequest,
    AgentResultResponse,
)
from app.services import agent_service

router = APIRouter(prefix="/agent", tags=["agent"])


async def get_current_agent(
    db: Annotated[AsyncSession, Depends(get_db_session)],
    authorization: Annotated[str | None, Header()] = None,
) -> ProbeAgent:
    """Authenticate probe agent via bearer token."""
    return await agent_service.authenticate_agent(db, authorization=authorization)


def _best_effort_wake_outbox() -> None:
    """Best-effort broker wake-up; Redis outage is harmless because PostgreSQL holds the outbox."""
    from app.core.celery_wakeup import wake_worker_task

    wake_worker_task("app.workers.tasks.process_outbox_events_task")


@router.post("/jobs/lease", response_model=AgentLeaseResponse, status_code=status.HTTP_200_OK)
async def lease_jobs(
    payload: AgentLeaseRequest,
    agent: Annotated[ProbeAgent, Depends(get_current_agent)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AgentLeaseResponse:
    now = datetime.now(UTC)
    keyring = KeyRing.from_settings(settings)
    jobs = await agent_service.lease_jobs_for_agent(
        db,
        agent=agent,
        max_jobs=payload.max_jobs,
        lease_seconds=payload.lease_seconds,
        keyring=keyring,
        now=now,
    )
    await db.commit()
    return AgentLeaseResponse(jobs=jobs)


@router.post(
    "/jobs/{job_id}/result",
    response_model=AgentResultResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_result(
    job_id: uuid.UUID,
    payload: AgentResultRequest,
    response: Response,
    agent: Annotated[ProbeAgent, Depends(get_current_agent)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> AgentResultResponse:
    now = datetime.now(UTC)
    check, duplicate = await agent_service.submit_job_result(
        db,
        agent=agent,
        job_id=job_id,
        payload=payload,
        now=now,
    )
    await db.commit()
    if duplicate:
        response.status_code = status.HTTP_200_OK
    else:
        _best_effort_wake_outbox()
    return AgentResultResponse(check_id=check.id, duplicate=duplicate)


@router.post("/heartbeat", response_model=AgentHeartbeatResponse, status_code=status.HTTP_200_OK)
async def heartbeat(
    payload: AgentHeartbeatRequest,
    agent: Annotated[ProbeAgent, Depends(get_current_agent)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> AgentHeartbeatResponse:
    del payload  # validated by schema
    updated = await agent_service.record_heartbeat(db, agent=agent, now=datetime.now(UTC))
    await db.commit()
    return AgentHeartbeatResponse(
        agent_id=updated.id,
        region=updated.region,
        last_seen_at=updated.last_seen_at or datetime.now(UTC),
    )
