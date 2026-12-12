"""Monitor model (README 9.2, docs/database.md)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

ALLOWED_HTTP_METHODS = ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")


class Monitor(Base):
    """Configured API endpoint monitor belonging to a team."""

    __tablename__ = "monitors"
    __table_args__ = (
        CheckConstraint("length(btrim(name)) > 0", name="name_nonempty"),
        CheckConstraint(
            "method IN ('GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS')",
            name="method_valid",
        ),
        CheckConstraint("interval_seconds BETWEEN 60 AND 300", name="interval_bounds"),
        CheckConstraint("timeout_ms BETWEEN 1000 AND 30000", name="timeout_bounds"),
        CheckConstraint("sla_target >= 0 AND sla_target <= 100", name="sla_target_bounds"),
        CheckConstraint("cardinality(expected_status_codes) >= 1", name="status_codes_nonempty"),
        Index(
            "ix_monitors_next_run_at_active",
            "next_run_at",
            postgresql_where=text("active IS TRUE"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("teams.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False, server_default=text("'GET'"))
    request_config_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    expected_status_codes: Mapped[list[int]] = mapped_column(
        ARRAY(SmallInteger),
        nullable=False,
        server_default=text("'{200}'"),
    )
    interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    timeout_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    sla_target: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        server_default=text("99.90"),
    )
    active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    next_run_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class MonitorHealthStatus(StrEnum):
    """Derived operational status for a monitor (unknown is never operational)."""

    OPERATIONAL = "operational"
    DEGRADED = "degraded"
    DOWN = "down"
    PENDING = "pending"
    UNKNOWN = "unknown"


class MonitorState(Base):
    """Worker-maintained current operational state for a monitor."""

    __tablename__ = "monitor_state"
    __table_args__ = (
        CheckConstraint(
            "status IN ('operational', 'degraded', 'down', 'pending', 'unknown')",
            name="status_valid",
        ),
        CheckConstraint("consecutive_failures >= 0", name="consecutive_failures_nonnegative"),
    )

    monitor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("monitors.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'pending'"),
    )
    consecutive_failures: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )
    last_check_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("checks.id", ondelete="RESTRICT"),
        nullable=True,
    )
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    status_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
