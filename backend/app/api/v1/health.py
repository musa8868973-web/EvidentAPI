"""Application health endpoint (README section 14)."""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness only. Dependency checks (DB, Redis) are added in a later phase."""
    return {"status": "ok"}
