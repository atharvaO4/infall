"""Unit tests for voting endpoints (requires no Docker or network).

The route issues, in order: paper lookup, conditional DELETE .. RETURNING (clears
a same-direction vote), then, only if nothing was cleared, an upsert, and finally
the totals query. Real-database behaviour (constraint, concurrency) is covered in
test_integration.py.
"""

from collections.abc import AsyncGenerator, Iterator
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from infall_api.auth import create_session
from infall_api.database import get_db
from infall_api.main import app
from infall_api.redis_client import get_redis


class FakeRedis:
    """In-memory Redis fake for testing."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.store[key] = value

    async def delete(self, key: str) -> None:
        self.store.pop(key, None)


@pytest.fixture
def fake_redis() -> FakeRedis:
    return FakeRedis()


@pytest.fixture(autouse=True)
def clear_overrides() -> Iterator[None]:
    yield
    app.dependency_overrides.clear()


def result(*, scalar: object = None, first: object = None, one: object = None) -> MagicMock:
    res = MagicMock()
    res.scalar.return_value = scalar
    res.first.return_value = first
    res.one.return_value = one
    return res


async def post_vote(fake_redis: FakeRedis, mock_db: AsyncMock, path: str) -> tuple[int, dict]:
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        cookies={"infall_session": session_id},
        headers={"X-CSRF-Token": csrf_token},
    ) as client:
        res = await client.post(path)
        return res.status_code, res.json()


def make_db(*results: MagicMock) -> AsyncMock:
    db = AsyncMock()
    db.execute.side_effect = list(results)
    return db


@pytest.mark.asyncio
async def test_vote_unauthenticated() -> None:
    """Voting without authentication returns 401."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post("/papers/2401.0001/vote")
        assert res.status_code == 401


@pytest.mark.asyncio
async def test_vote_missing_csrf(fake_redis: FakeRedis) -> None:
    """Voting without X-CSRF-Token header returns 403."""
    session_id, _ = await create_session(fake_redis, user_id=1, username="alice")

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_redis] = override_redis
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        cookies={"infall_session": session_id},
    ) as client:
        res = await client.post("/papers/2401.0001/vote")
        assert res.status_code == 403
        assert "CSRF" in res.json()["detail"]


@pytest.mark.asyncio
async def test_vote_invalid_direction(fake_redis: FakeRedis) -> None:
    """Only 'up' and 'down' are accepted."""
    status, _ = await post_vote(fake_redis, make_db(), "/papers/2401.0001/vote?direction=sideways")
    assert status == 422


@pytest.mark.asyncio
async def test_vote_paper_not_found(fake_redis: FakeRedis) -> None:
    """Voting on a nonexistent paper returns 404 and writes nothing."""
    db = make_db(result(scalar=None))
    status, data = await post_vote(fake_redis, db, "/papers/nonexistent/vote")
    assert status == 404
    assert "not found" in data["detail"]
    db.commit.assert_not_called()


@pytest.mark.asyncio
async def test_vote_up_new(fake_redis: FakeRedis) -> None:
    """A first upvote is upserted and reported as voted up."""
    db = make_db(
        result(scalar=10),  # paper id
        result(first=None),  # nothing cleared
        result(),  # upsert
        result(one=(1, 1, 0)),  # totals
    )
    status, data = await post_vote(fake_redis, db, "/papers/2401.0001/vote?direction=up")
    assert status == 200
    assert data == {
        "voted": True,
        "vote_direction": "up",
        "vote_score": 1,
        "up_count": 1,
        "down_count": 0,
    }
    assert db.execute.await_count == 4
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_vote_up_toggle_off(fake_redis: FakeRedis) -> None:
    """Upvoting again clears the vote and skips the upsert."""
    db = make_db(
        result(scalar=10),
        result(first=(99,)),  # existing upvote deleted
        result(one=(0, 0, 0)),
    )
    status, data = await post_vote(fake_redis, db, "/papers/2401.0001/vote?direction=up")
    assert status == 200
    assert data["voted"] is False
    assert data["vote_direction"] is None
    assert data["vote_score"] == 0
    assert db.execute.await_count == 3
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_vote_flip_up_to_down(fake_redis: FakeRedis) -> None:
    """Downvoting over an upvote flips it through the upsert."""
    db = make_db(
        result(scalar=10),
        result(first=None),  # no existing *down* vote to clear
        result(),  # upsert flips value to -1
        result(one=(-1, 0, 1)),
    )
    status, data = await post_vote(fake_redis, db, "/papers/2401.0001/vote?direction=down")
    assert status == 200
    assert data["voted"] is True
    assert data["vote_direction"] == "down"
    assert data["vote_score"] == -1
    assert data["up_count"] == 0
    assert data["down_count"] == 1


@pytest.mark.asyncio
async def test_vote_default_direction_is_up(fake_redis: FakeRedis) -> None:
    """Omitting the direction keeps the original upvote behaviour."""
    db = make_db(result(scalar=10), result(first=None), result(), result(one=(1, 1, 0)))
    status, data = await post_vote(fake_redis, db, "/papers/2401.0001/vote")
    assert status == 200
    assert data["vote_direction"] == "up"
