"""Database engine and session management for InFall API."""

import os
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

DEFAULT_DATABASE_URL = "postgresql+asyncpg://infall:infall@localhost:5432/infall"


def get_database_url() -> str:
    """Get the database URL from environment or fallback to default."""
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


engine = create_async_engine(get_database_url(), pool_pre_ping=True)
async_session_maker = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency that yields an async database session."""
    async with async_session_maker() as session:
        yield session
