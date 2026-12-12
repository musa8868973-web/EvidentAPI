"""Model: checks, append-only evidence enforced by PostgreSQL trigger (README 9.2)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Check(Base):
    """Immutable historical monitoring check result."""

    __tablename__ = "checks"
    __table_args__ = (
        CheckConstraint(
            "status_code IS NULL OR (status_code BETWEEN 100 AND 599)",
            name="status_code_valid",
        ),
        CheckConstraint(
            "response_ms IS NULL OR response_ms >= 0",
            name="response_ms_nonnegative",
        ),
        Index(
            "ix_checks_monitor_id_checked_at_desc",
            "monitor_id",
            text("checked_at DESC"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    monitor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("monitors.id", ondelete="RESTRICT"),
        nullable=False,
    )
    probe_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("probe_jobs.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("probe_agents.id", ondelete="RESTRICT"),
        nullable=False,
    )
    region: Mapped[str] = mapped_column(String(50), nullable=False)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    status_code: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    response_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
