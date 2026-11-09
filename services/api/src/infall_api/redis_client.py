"""Redis client management for session storage and caching."""

import os
from collections.abc import AsyncGenerator

import redis.asyncio as aioredis

DEFAULT_REDIS_URL = "redis://localhost:6379/0"

_redis_client: aioredis.Redis | None = None


def get_redis_url() -> str:
    """Get Redis URL from environment or return default."""
    return os.environ.get("REDIS_URL", DEFAULT_REDIS_URL)


def get_redis_pool() -> aioredis.Redis:
    """Get or create singleton Redis client."""
    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(
            get_redis_url(),
            decode_responses=True,
            socket_timeout=5.0,
        )
    return _redis_client


async def close_redis() -> None:
    """Close the global Redis client if initialized."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None



async def get_redis() -> AsyncGenerator[aioredis.Redis, None]:
    """Dependency that yields an async Redis client."""
    client = get_redis_pool()
    yield client
