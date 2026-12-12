"""Model, constraint, index, and migration tests for Module 1.1 (Identity & Tenancy)."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.db.base import Base
from app.models import AuthSession, Team, TeamMember, TeamRole, User

BACKEND_DIR = Path(__file__).resolve().parents[1]


# --- Metadata & Migration Structure Tests (no live DB required) ---


def test_identity_models_are_registered_on_base_metadata() -> None:
    expected_tables = {"users", "auth_sessions", "teams", "team_members"}
    assert expected_tables.issubset(Base.metadata.tables.keys())


def test_identity_models_use_uuid_pks_and_timezone_aware_timestamps() -> None:
    for table_name in ("users", "auth_sessions", "teams", "team_members"):
        table = Base.metadata.tables[table_name]
        pk_cols = list(table.primary_key.columns)
        assert len(pk_cols) == 1
        assert pk_cols[0].name == "id"
        assert pk_cols[0].type.python_type is uuid.UUID
        assert table.c.created_at.type.timezone is True

    assert Base.metadata.tables["users"].c.email_verified_at.type.timezone is True
    assert Base.metadata.tables["auth_sessions"].c.expires_at.type.timezone is True
    assert Base.metadata.tables["auth_sessions"].c.revoked_at.type.timezone is True


def test_identity_foreign_keys_enforce_restrict_deletion() -> None:
    auth_fks = list(Base.metadata.tables["auth_sessions"].foreign_keys)
    assert len(auth_fks) == 1
    assert auth_fks[0].ondelete == "RESTRICT"

    member_fks = list(Base.metadata.tables["team_members"].foreign_keys)
    assert len(member_fks) == 2
    assert all(fk.ondelete == "RESTRICT" for fk in member_fks)


def test_migration_0001_exists_and_is_head() -> None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    script = ScriptDirectory.from_config(config)
    rev_0001 = script.get_revision("0001")
    assert rev_0001 is not None
    assert rev_0001.down_revision is None
    assert "0005" in script.get_heads()


# --- Live PostgreSQL Constraint, Session, and Migration Tests ---


@pytest.mark.db
def test_migration_0001_creates_expected_indexes_and_constraints(
    sync_db_session: Session,
) -> None:
    inspector = inspect(sync_db_session.get_bind())
    auth_indexes = {idx["name"] for idx in inspector.get_indexes("auth_sessions")}
    assert "ix_auth_sessions_user_id" in auth_indexes
    assert "ix_auth_sessions_expires_at" in auth_indexes

    member_indexes = {idx["name"] for idx in inspector.get_indexes("team_members")}
    assert "ix_team_members_user_id" in member_indexes

    version = sync_db_session.execute(
        text("SELECT version_num FROM alembic_version")
    ).scalar_one()
    assert version == "0005"


@pytest.mark.db
async def test_user_and_auth_session_roundtrip_async(db_session: AsyncSession) -> None:
    user = User(email="alice@example.com", password_hash="$argon2id$v=19$m=65536,t=3,p=4$test")
    db_session.add(user)
    await db_session.flush()

    assert isinstance(user.id, uuid.UUID)
    assert user.is_active is True
    assert user.email_verified_at is None
    assert user.created_at.tzinfo is not None

    token_hash = hashlib.sha256(b"raw-secret-token").digest()
    session = AuthSession(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )
    db_session.add(session)
    await db_session.commit()

    assert isinstance(session.id, uuid.UUID)
    assert session.revoked_at is None


@pytest.mark.db
def test_team_and_member_roundtrip_sync(sync_db_session: Session) -> None:
    user = User(email="owner@example.com", password_hash="$argon2id$test")
    team = Team(name="Acme Corp", slug="acme-corp")
    sync_db_session.add_all([user, team])
    sync_db_session.flush()

    member = TeamMember(team_id=team.id, user_id=user.id, role=TeamRole.OWNER)
    sync_db_session.add(member)
    sync_db_session.commit()

    assert isinstance(team.id, uuid.UUID)
    assert isinstance(member.id, uuid.UUID)
    assert member.role == "owner"


@pytest.mark.db
async def test_user_email_must_be_lowercase_and_unique(db_session: AsyncSession) -> None:
    upper = User(email="Bob@Example.com", password_hash="$argon2id$test")
    db_session.add(upper)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

    first = User(email="bob@example.com", password_hash="$argon2id$test")
    db_session.add(first)
    await db_session.flush()

    duplicate = User(email="bob@example.com", password_hash="$argon2id$test")
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.db
async def test_auth_session_token_hash_must_be_32_bytes_and_unique(
    db_session: AsyncSession,
) -> None:
    user = User(email="carol@example.com", password_hash="$argon2id$test")
    db_session.add(user)
    await db_session.flush()

    bad_len = AuthSession(
        user_id=user.id,
        token_hash=b"too-short",
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    db_session.add(bad_len)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

    user = User(email="carol2@example.com", password_hash="$argon2id$test")
    db_session.add(user)
    await db_session.flush()

    digest = hashlib.sha256(b"token-1").digest()
    db_session.add(
        AuthSession(
            user_id=user.id,
            token_hash=digest,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    await db_session.flush()

    db_session.add(
        AuthSession(
            user_id=user.id,
            token_hash=digest,
            expires_at=datetime.now(UTC) + timedelta(hours=2),
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.db
async def test_team_member_role_and_membership_uniqueness(db_session: AsyncSession) -> None:
    user = User(email="dave@example.com", password_hash="$argon2id$test")
    team = Team(name="Beta Labs", slug="beta-labs")
    db_session.add_all([user, team])
    await db_session.flush()

    bad_role = TeamMember(team_id=team.id, user_id=user.id, role="superadmin")
    db_session.add(bad_role)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

    user = User(email="dave2@example.com", password_hash="$argon2id$test")
    team = Team(name="Gamma Labs", slug="gamma-labs")
    db_session.add_all([user, team])
    await db_session.flush()

    db_session.add(TeamMember(team_id=team.id, user_id=user.id, role=TeamRole.ADMIN))
    await db_session.flush()

    db_session.add(TeamMember(team_id=team.id, user_id=user.id, role=TeamRole.MEMBER))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.db
async def test_deleting_user_with_session_or_membership_is_restricted(
    db_session: AsyncSession,
) -> None:
    user = User(email="eve@example.com", password_hash="$argon2id$test")
    db_session.add(user)
    await db_session.flush()

    db_session.add(
        AuthSession(
            user_id=user.id,
            token_hash=hashlib.sha256(b"eve-session").digest(),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    await db_session.flush()

    await db_session.delete(user)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()
