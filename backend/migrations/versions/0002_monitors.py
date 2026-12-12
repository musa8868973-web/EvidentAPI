"""Create monitors table with constraints and partial active-schedule index.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "monitors",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("team_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("method", sa.String(length=10), server_default=sa.text("'GET'"), nullable=False),
        sa.Column("request_config_ciphertext", sa.LargeBinary(), nullable=True),
        sa.Column(
            "expected_status_codes",
            postgresql.ARRAY(sa.SmallInteger()),
            server_default=sa.text("'{200}'"),
            nullable=False,
        ),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("timeout_ms", sa.Integer(), nullable=False),
        sa.Column(
            "sla_target",
            sa.Numeric(precision=5, scale=2),
            server_default=sa.text("99.90"),
            nullable=False,
        ),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("length(btrim(name)) > 0", name=op.f("ck_monitors_name_nonempty")),
        sa.CheckConstraint(
            "method IN ('GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS')",
            name=op.f("ck_monitors_method_valid"),
        ),
        sa.CheckConstraint(
            "interval_seconds BETWEEN 60 AND 300",
            name=op.f("ck_monitors_interval_bounds"),
        ),
        sa.CheckConstraint(
            "timeout_ms BETWEEN 1000 AND 30000",
            name=op.f("ck_monitors_timeout_bounds"),
        ),
        sa.CheckConstraint(
            "sla_target >= 0 AND sla_target <= 100",
            name=op.f("ck_monitors_sla_target_bounds"),
        ),
        sa.CheckConstraint(
            "cardinality(expected_status_codes) >= 1",
            name=op.f("ck_monitors_status_codes_nonempty"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_monitors_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.id"],
            name=op.f("fk_monitors_team_id_teams"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_monitors")),
    )
    op.create_index(op.f("ix_monitors_team_id"), "monitors", ["team_id"], unique=False)
    op.create_index(
        "ix_monitors_next_run_at_active",
        "monitors",
        ["next_run_at"],
        unique=False,
        postgresql_where=sa.text("active IS TRUE"),
    )


def downgrade() -> None:
    op.drop_index("ix_monitors_next_run_at_active", table_name="monitors")
    op.drop_index(op.f("ix_monitors_team_id"), table_name="monitors")
    op.drop_table("monitors")
