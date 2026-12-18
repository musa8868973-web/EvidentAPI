"""ASYNC engine and session factory (asyncpg) for FastAPI request handling only.

Celery tasks must not use this module; they use ``app.db.sync_session``.
Created lazily so importing never needs a live database.
"""

from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import get_settings


@lru_cache
def get_engine() -> AsyncEngine:
    settings = get_settings()
    url, connect_args = settings.async_database_config
    if settings.should_use_null_pool:
        return create_async_engine(
            url,
            poolclass=NullPool,
            pool_pre_ping=True,
            connect_args=connect_args,
        )
    return create_async_engine(
        url,
        pool_pre_ping=True,
        pool_size=settings.db_api_pool_size,
        max_overflow=settings.db_api_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_recycle=settings.db_pool_recycle_seconds,
        connect_args=connect_args,
    )


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)
