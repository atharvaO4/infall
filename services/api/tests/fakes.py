"""Shared test doubles for the API unit tests (no Docker or network)."""

from collections.abc import AsyncGenerator, Callable, Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from infall_api.database import get_db
from infall_api.main import app
from infall_api.redis_client import get_redis


class FakeRedis:
    """In-memory Redis fake with the commands the API uses."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttl: dict[str, int] = {}

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.store[key] = value

    async def delete(self, key: str) -> None:
        self.store.pop(key, None)

    async def incr(self, key: str) -> int:
        value = int(self.store.get(key, "0")) + 1
        self.store[key] = str(value)
        return value

    async def expire(self, key: str, seconds: int) -> None:
        self.ttl[key] = seconds


def result(
    *,
    scalar: Any = None,
    first: Any = None,
    all: list[Any] | None = None,
    one: Any = None,
    scalar_one: Any = None,
    scalar_one_or_none: Any = None,
) -> MagicMock:
    """A fake SQLAlchemy result answering whichever accessor the route calls."""
    res = MagicMock()
    res.scalar.return_value = scalar
    res.first.return_value = first
    res.all.return_value = all if all is not None else []
    res.one.return_value = one
    res.scalar_one.return_value = scalar_one
    res.scalar_one_or_none.return_value = scalar_one_or_none
    return res


@contextmanager
def overrides(
    db: AsyncMock | None = None,
    redis: FakeRedis | None = None,
    extra: dict[Callable[..., Any], Callable[..., Any]] | None = None,
) -> Iterator[None]:
    """Install dependency overrides for one test and always remove them."""
    if db is not None:

        async def override_db() -> AsyncGenerator[AsyncMock, None]:
            yield db

        app.dependency_overrides[get_db] = override_db
    if redis is not None:

        async def override_redis() -> AsyncGenerator[FakeRedis, None]:
            yield redis

        app.dependency_overrides[get_redis] = override_redis
    for dependency, replacement in (extra or {}).items():
        app.dependency_overrides[dependency] = replacement
    try:
        yield
    finally:
        app.dependency_overrides.clear()
