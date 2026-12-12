"""Import every model module here so Alembic autogenerate can see them on Base.metadata."""

from app.models.alert import (
    AlertChannel,
    AlertChannelType,
    AlertDeliveryStatus,
    AlertEvent,
    AlertEventType,
    AlertRule,
)
from app.models.check import Check
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.maintenance import MaintenanceWindow
from app.models.monitor import Monitor, MonitorHealthStatus, MonitorState
from app.models.outbox import OutboxEvent, OutboxStatus
from app.models.probe import ProbeAgent, ProbeJob, ProbeJobStatus
from app.models.report import Report
from app.models.team import Team, TeamMember, TeamRole
from app.models.user import AuthSession, User

__all__ = [
    "AlertChannel",
    "AlertChannelType",
    "AlertDeliveryStatus",
    "AlertEvent",
    "AlertEventType",
    "AlertRule",
    "AuthSession",
    "Check",
    "Incident",
    "IncidentSeverity",
    "IncidentStatus",
    "MaintenanceWindow",
    "Monitor",
    "MonitorHealthStatus",
    "MonitorState",
    "OutboxEvent",
    "OutboxStatus",
    "ProbeAgent",
    "ProbeJob",
    "ProbeJobStatus",
    "Report",
    "Team",
    "TeamMember",
    "TeamRole",
    "User",
]
