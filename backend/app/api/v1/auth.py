"""Authentication routes (README section 14)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user, require_csrf, require_origin
from app.core.config import Settings, get_settings
from app.core.rate_limit import (
    AsyncRateLimitStore,
    enforce_rate_limit,
    extract_client_ip,
    get_redis,
)
from app.core.security import create_csrf_token
from app.db.dependencies import get_db_session
from app.models.user import AuthSession, User
from app.schemas.auth import LoginRequest, RegisterRequest, UserResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request, settings: Settings) -> str:
    return extract_client_ip(request, settings.trusted_proxy_set)


def _set_auth_cookies(
    response: Response,
    *,
    settings: Settings,
    raw_session_token: str,
    auth_session: AuthSession,
) -> None:
    csrf_token = create_csrf_token(
        settings.app_secret_key.get_secret_value(),
        auth_session.id,
    )
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_ttl_seconds,
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_ttl_seconds,
        path="/",
    )


def _clear_auth_cookies(response: Response, *, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.delete_cookie(
        key=settings.csrf_cookie_name,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    _: Annotated[None, Depends(require_origin)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    redis: Annotated[AsyncRateLimitStore, Depends(get_redis)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    ip = _client_ip(request, settings)
    await enforce_rate_limit(
        redis,
        key=f"rl:register:ip:{ip}",
        limit=settings.auth_rate_limit_register_per_minute,
        window_seconds=60,
    )
    user, auth_session, raw_token = await auth_service.register_user(
        db,
        email=payload.email,
        password=payload.password,
        session_ttl_seconds=settings.session_ttl_seconds,
    )
    await db.commit()
    _set_auth_cookies(
        response,
        settings=settings,
        raw_session_token=raw_token,
        auth_session=auth_session,
    )
    return user


@router.post("/login", response_model=UserResponse, status_code=status.HTTP_200_OK)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    _: Annotated[None, Depends(require_origin)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    redis: Annotated[AsyncRateLimitStore, Depends(get_redis)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    ip = _client_ip(request, settings)
    await enforce_rate_limit(
        redis,
        key=f"rl:login:ip:{ip}",
        limit=settings.auth_rate_limit_login_per_minute,
        window_seconds=60,
    )
    await enforce_rate_limit(
        redis,
        key=f"rl:login:email:{payload.email}",
        limit=settings.auth_rate_limit_login_per_minute,
        window_seconds=60,
    )
    user, auth_session, raw_token = await auth_service.login_user(
        db,
        email=payload.email,
        password=payload.password,
        session_ttl_seconds=settings.session_ttl_seconds,
    )
    await db.commit()
    _set_auth_cookies(
        response,
        settings=settings,
        raw_session_token=raw_token,
        auth_session=auth_session,
    )
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    session_and_user: Annotated[tuple[AuthSession, User], Depends(require_csrf)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    auth_session, _ = session_and_user
    await auth_service.revoke_session(auth_session)
    await db.commit()
    _clear_auth_cookies(response, settings=settings)


@router.get("/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
async def me(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    return user

