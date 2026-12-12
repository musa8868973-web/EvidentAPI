"""Model: reports, preserving calculation snapshot, SLA target, and PDF SHA-256."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Report(Base):
    """Immutable generated SLA/reliability PDF report with calculation snapshot."""

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("period_end > period_start", name="period_valid"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("uptime_pct >= 0 AND uptime_pct <= 100", name="uptime_pct_bounds"),
        CheckConstraint(
            "sla_target_snapshot >= 0 AND sla_target_snapshot <= 100",
            name="sla_target_bounds",
        ),
        CheckConstraint("octet_length(pdf_sha256) = 64", name="pdf_sha256_hex_len"),
        Index("ix_reports_monitor_generated", "monitor_id", text("generated_at DESC")),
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
    monitor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("monitors.id", ondelete="RESTRICT"),
        nullable=False,
    )
    generated_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, server_default=text("'UTC'"))
    uptime_pct: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    downtime_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    missing_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    excluded_maintenance_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    sla_target_snapshot: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    sla_met: Mapped[bool] = mapped_column(Boolean, nullable=False)
    incident_count: Mapped[int] = mapped_column(Integer, nullable=False)
    calculation_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    pdf_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    pdf_bytes: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
