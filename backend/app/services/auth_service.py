"""Async authentication service (FastAPI side only)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_dummy_password,
    verify_password,
)
from app.models.user import AuthSession, User


async def register_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    session_ttl_seconds: int,
) -> tuple[User, AuthSession, str]:
    """Create a new user and initial session. Caller owns the transaction commit."""
    normalized_email = email.strip().lower()
    existing = await session.scalar(select(User.id).where(User.email == normalized_email))
    if existing is not None:
        raise ConflictError("An account with this email already exists.")

    user = User(
        email=normalized_email,
        password_hash=hash_password(password),
        is_active=True,
        email_verified_at=None,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise ConflictError("An account with this email already exists.") from exc

    raw_token, auth_session = await _create_auth_session(
        session, user=user, session_ttl_seconds=session_ttl_seconds
    )
    return user, auth_session, raw_token


async def login_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    session_ttl_seconds: int,
) -> tuple[User, AuthSession, str]:
    """Authenticate credentials using constant-time dummy verification on unknown email."""
    normalized_email = email.strip().lower()
    user = await session.scalar(select(User).where(User.email == normalized_email))

    if user is None:
        verify_dummy_password(password)
        raise AuthenticationError("Invalid email or password.")

    if not verify_password(password, user.password_hash) or not user.is_active:
        raise AuthenticationError("Invalid email or password.")

    raw_token, auth_session = await _create_auth_session(
        session, user=user, session_ttl_seconds=session_ttl_seconds
    )
    return user, auth_session, raw_token


async def get_active_session_and_user(
    session: AsyncSession,
    *,
    raw_token: str,
) -> tuple[AuthSession, User]:
    """Validate a raw opaque session token against non-revoked, unexpired sessions."""
    token_digest = hash_session_token(raw_token)
    now = datetime.now(UTC)
    stmt = (
        select(AuthSession, User)
        .join(User, AuthSession.user_id == User.id)
        .where(
            AuthSession.token_hash == token_digest,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
            User.is_active.is_(True),
        )
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        raise AuthenticationError("Authentication required.")
    return row[0], row[1]


async def revoke_session(auth_session: AuthSession) -> None:
    """Mark an active session as revoked. Caller owns the transaction commit."""
    if auth_session.revoked_at is None:
        auth_session.revoked_at = datetime.now(UTC)


async def _create_auth_session(
    session: AsyncSession,
    *,
    user: User,
    session_ttl_seconds: int,
) -> tuple[str, AuthSession]:
    raw_token = generate_session_token()
    now = datetime.now(UTC)
    auth_session = AuthSession(
        user_id=user.id,
        token_hash=hash_session_token(raw_token),
        expires_at=now + timedelta(seconds=session_ttl_seconds),
    )
    session.add(auth_session)
    await session.flush()
    return raw_token, auth_session

