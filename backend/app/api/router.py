"""Aggregates all v1 routers under the /api/v1 prefix."""

from fastapi import APIRouter

from app.api.v1 import (
    agents,
    alerts,
    auth,
    health,
    incidents,
    maintenance,
    monitors,
    reports,
    teams,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(teams.router)
api_router.include_router(monitors.router)
api_router.include_router(agents.router)
api_router.include_router(incidents.router)
api_router.include_router(alerts.router)
api_router.include_router(maintenance.router)
api_router.include_router(reports.router)
