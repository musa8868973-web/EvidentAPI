"""FastAPI request dependencies for authentication, Origin, and CSRF protection."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError
from app.core.security import is_valid_request_origin, verify_csrf_token
from app.db.dependencies import get_db_session
from app.models.user import AuthSession, User
from app.services import auth_service


def require_origin(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Enforce strict Origin (or Referer fallback) validation on state-changing requests."""
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    valid = is_valid_request_origin(
        origin_header=request.headers.get("origin"),
        referer_header=request.headers.get("referer"),
        allowed_frontend_url=settings.frontend_url,
        allowed_origins=settings.allowed_origins_list,
    )
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid request origin.",
        )


async def get_current_session_and_user(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> tuple[AuthSession, User]:
    """Resolve and validate the current authenticated session and active user."""
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    try:
        return await auth_service.get_active_session_and_user(db, raw_token=raw_token)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        ) from exc


async def get_current_user(
    session_and_user: Annotated[tuple[AuthSession, User], Depends(get_current_session_and_user)],
) -> User:
    """Return the authenticated active User."""
    return session_and_user[1]


def require_csrf(
    request: Request,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(get_current_session_and_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[None, Depends(require_origin)],
) -> tuple[AuthSession, User]:
    """Enforce strict Origin + session-bound HMAC-signed CSRF validation."""
    auth_session, _ = session_and_user
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        cookie_token = request.cookies.get(settings.csrf_cookie_name)
        header_token = request.headers.get("x-csrf-token")
        ok = verify_csrf_token(
            secret_key=settings.app_secret_key.get_secret_value(),
            session_id=auth_session.id,
            cookie_token=cookie_token,
            header_token=header_token,
        )
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid CSRF token.",
            )
    return session_and_user
