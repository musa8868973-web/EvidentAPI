"""FastAPI dependencies for database access."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session_factory


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """Yield one session per request.

    The route handler (entrypoint) owns the transaction and commits once; services
    receive the session, may flush(), and never commit. Uncommitted work rolls back.
    """
    async with get_session_factory()() as session:
        yield session
