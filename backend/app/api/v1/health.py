"""Application health and readiness endpoints (README section 14)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.rate_limit import get_redis_client
from app.db.dependencies import get_db_session

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness check (no external dependencies)."""
    return {"status": "ok"}


@router.get("/health/ready")
async def readiness(
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str]:
    """Readiness check verifying PostgreSQL (and Redis if configured)."""
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable.",
        ) from exc

    redis_status = "memory"
    if not settings.redis_url.startswith("memory://"):
        try:
            await get_redis_client().ping()
            redis_status = "ok"
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Redis is unavailable.",
            ) from exc

    return {"status": "ok", "database": "ok", "redis": redis_status}
