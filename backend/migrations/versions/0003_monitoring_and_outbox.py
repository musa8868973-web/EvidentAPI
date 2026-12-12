"""Create probe_agents, probe_jobs, checks (append-only), outbox_events, and monitor_state.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "probe_agents",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("region", sa.String(length=50), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("length(btrim(name)) > 0", name=op.f("ck_probe_agents_name_nonempty")),
        sa.CheckConstraint(
            "length(btrim(region)) > 0",
            name=op.f("ck_probe_agents_region_nonempty"),
        ),
        sa.CheckConstraint(
            "octet_length(token_hash) = 32",
            name=op.f("ck_probe_agents_token_hash_sha256_len"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_probe_agents")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_probe_agents_token_hash")),
    )
    op.create_index(op.f("ix_probe_agents_region"), "probe_agents", ["region"], unique=False)

    op.create_table(
        "probe_jobs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("monitor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("region", sa.String(length=50), nullable=False),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_token_hash", sa.LargeBinary(length=32), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'leased', 'completed', 'failed', 'expired')",
            name=op.f("ck_probe_jobs_status_valid"),
        ),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_probe_jobs_attempts_nonnegative")),
        sa.CheckConstraint(
            "lease_token_hash IS NULL OR octet_length(lease_token_hash) = 32",
            name=op.f("ck_probe_jobs_lease_token_hash_sha256_len"),
        ),
        sa.ForeignKeyConstraint(
            ["agent_id"],
            ["probe_agents.id"],
            name=op.f("fk_probe_jobs_agent_id_probe_agents"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["monitor_id"],
            ["monitors.id"],
            name=op.f("fk_probe_jobs_monitor_id_monitors"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_probe_jobs")),
        sa.UniqueConstraint(
            "monitor_id",
            "region",
            "scheduled_at",
            name=op.f("uq_probe_jobs_monitor_id"),
        ),
    )
    op.create_index(
        "ix_probe_jobs_region_status_scheduled",
        "probe_jobs",
        ["region", "status", "scheduled_at"],
        unique=False,
    )
    op.create_index(
        "ix_probe_jobs_status_lease_expires_at",
        "probe_jobs",
        ["status", "lease_expires_at"],
        unique=False,
    )

    op.create_table(
        "checks",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("monitor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("probe_job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("region", sa.String(length=50), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("status_code", sa.SmallInteger(), nullable=True),
        sa.Column("response_ms", sa.Integer(), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.CheckConstraint(
            "status_code IS NULL OR (status_code BETWEEN 100 AND 599)",
            name=op.f("ck_checks_status_code_valid"),
        ),
        sa.CheckConstraint(
            "response_ms IS NULL OR response_ms >= 0",
            name=op.f("ck_checks_response_ms_nonnegative"),
        ),
        sa.ForeignKeyConstraint(
            ["agent_id"],
            ["probe_agents.id"],
            name=op.f("fk_checks_agent_id_probe_agents"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["monitor_id"],
            ["monitors.id"],
            name=op.f("fk_checks_monitor_id_monitors"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["probe_job_id"],
            ["probe_jobs.id"],
            name=op.f("fk_checks_probe_job_id_probe_jobs"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_checks")),
        sa.UniqueConstraint("probe_job_id", name=op.f("uq_checks_probe_job_id")),
    )
    op.create_index(
        "ix_checks_monitor_id_checked_at_desc",
        "checks",
        ["monitor_id", sa.text("checked_at DESC")],
        unique=False,
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_checks_mutation()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'checks table is append-only: % is not permitted', TG_OP;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_checks_append_only
        BEFORE UPDATE OR DELETE ON checks
        FOR EACH ROW
        EXECUTE FUNCTION prevent_checks_mutation();
        """
    )

    op.create_table(
        "outbox_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("aggregate_type", sa.String(length=50), nullable=False),
        sa.Column("aggregate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("monitor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dedupe_key", sa.String(length=160), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'processed', 'dead')",
            name=op.f("ck_outbox_events_status_valid"),
        ),
        sa.CheckConstraint(
            "attempts >= 0",
            name=op.f("ck_outbox_events_attempts_nonnegative"),
        ),
        sa.ForeignKeyConstraint(
            ["monitor_id"],
            ["monitors.id"],
            name=op.f("fk_outbox_events_monitor_id_monitors"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox_events")),
        sa.UniqueConstraint("dedupe_key", name=op.f("uq_outbox_events_dedupe_key")),
    )
    op.create_index(
        "ix_outbox_events_available_pending",
        "outbox_events",
        ["available_at"],
        unique=False,
        postgresql_where=sa.text("status IN ('pending', 'processing')"),
    )
    op.create_index(
        op.f("ix_outbox_events_monitor_id"),
        "outbox_events",
        ["monitor_id"],
        unique=False,
    )

    op.create_table(
        "monitor_state",
        sa.Column("monitor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column(
            "consecutive_failures",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("last_check_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status_changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('operational', 'degraded', 'down', 'pending', 'unknown')",
            name=op.f("ck_monitor_state_status_valid"),
        ),
        sa.CheckConstraint(
            "consecutive_failures >= 0",
            name=op.f("ck_monitor_state_consecutive_failures_nonnegative"),
        ),
        sa.ForeignKeyConstraint(
            ["last_check_id"],
            ["checks.id"],
            name=op.f("fk_monitor_state_last_check_id_checks"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["monitor_id"],
            ["monitors.id"],
            name=op.f("fk_monitor_state_monitor_id_monitors"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("monitor_id", name=op.f("pk_monitor_state")),
    )


def downgrade() -> None:
    op.drop_table("monitor_state")
    op.drop_index(op.f("ix_outbox_events_monitor_id"), table_name="outbox_events")
    op.drop_index("ix_outbox_events_available_pending", table_name="outbox_events")
    op.drop_table("outbox_events")
    op.execute("DROP TRIGGER IF EXISTS trg_checks_append_only ON checks;")
    op.execute("DROP FUNCTION IF EXISTS prevent_checks_mutation();")
    op.drop_index("ix_checks_monitor_id_checked_at_desc", table_name="checks")
    op.drop_table("checks")
    op.drop_index("ix_probe_jobs_status_lease_expires_at", table_name="probe_jobs")
    op.drop_index("ix_probe_jobs_region_status_scheduled", table_name="probe_jobs")
    op.drop_table("probe_jobs")
    op.drop_index(op.f("ix_probe_agents_region"), table_name="probe_agents")
    op.drop_table("probe_agents")
