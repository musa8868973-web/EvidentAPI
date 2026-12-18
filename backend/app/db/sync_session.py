"""SYNC engine and session factory (psycopg) for standard Celery tasks only.

FastAPI request handlers must not use this module; they use ``app.db.session`` (async).
Both talk to the same PostgreSQL database and share the models on ``app.db.base.Base``.

Lifecycle rules:
- One ``Session`` per task invocation, opened with ``sync_session()`` and always closed.
- The task (entrypoint) owns the transaction and calls ``session.commit()`` once. Services
  receive the session, may ``flush()``, and never commit. Leaving the block without a commit
  rolls back, mirroring the async dependency in ``app.db.dependencies``.
- Sessions are never shared across tasks, threads, or processes.
- The engine is created lazily, i.e. after the Celery prefork child starts, so a pool is
  never inherited across ``fork()``. Do not call ``get_sync_engine()`` at import time.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings


@lru_cache
def get_sync_engine() -> Engine:
    settings = get_settings()
    connect_args = (
        {"prepare_threshold": None} if settings.is_supabase_transaction_pooler else {}
    )
    if settings.should_use_null_pool:
        return create_engine(
            settings.sync_database_url,
            poolclass=NullPool,
            pool_pre_ping=True,
            connect_args=connect_args,
        )
    return create_engine(
        settings.sync_database_url,
        pool_pre_ping=True,
        pool_size=settings.db_worker_pool_size,
        max_overflow=settings.db_worker_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_recycle=settings.db_pool_recycle_seconds,
        connect_args=connect_args,
    )


@lru_cache
def get_sync_session_factory() -> sessionmaker[Session]:
    return sessionmaker(get_sync_engine(), expire_on_commit=False)


@contextmanager
def sync_session() -> Iterator[Session]:
    """Yield a session for one unit of work and close it afterwards."""
    session = get_sync_session_factory()()
    try:
        yield session
    finally:
        session.close()
