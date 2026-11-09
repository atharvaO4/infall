"""Unit tests for voting endpoints (requires no Docker or network)."""

from collections.abc import AsyncGenerator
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


@pytest.mark.asyncio
async def test_vote_unauthenticated() -> None:
    """Voting without authentication returns 401."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/papers/2401.0001/vote")
        assert res.status_code == 401


@pytest.mark.asyncio
async def test_vote_missing_csrf(fake_redis: FakeRedis) -> None:
    """Voting without X-CSRF-Token header returns 403."""
    session_id, _ = await create_session(fake_redis, user_id=1, username="alice")

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_redis] = override_redis
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            cookies={"infall_session": session_id},
        ) as client:
            res = await client.post("/papers/2401.0001/vote")
            assert res.status_code == 403
            assert "CSRF" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_vote_paper_not_found(fake_redis: FakeRedis) -> None:
    """Voting on a nonexistent paper returns 404."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    mock_db = AsyncMock()
    # Paper lookup returns None
    mock_paper_result = MagicMock()
    mock_paper_result.first.return_value = None
    mock_db.execute.return_value = mock_paper_result

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            cookies={"infall_session": session_id},
            headers={"X-CSRF-Token": csrf_token},
        ) as client:
            res = await client.post("/papers/nonexistent/vote")
            assert res.status_code == 404
            assert "not found" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_vote_toggle_on(fake_redis: FakeRedis) -> None:
    """Voting when not previously voted adds a vote and returns voted=True."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()

    # 1st query: paper lookup -> found paper with id=10
    res_paper = MagicMock()
    res_paper.first.return_value = (10,)

    # 2nd query: existing vote check -> None (not voted yet)
    res_vote = MagicMock()
    res_vote.first.return_value = None

    # 3rd query: count votes -> 1
    res_count = MagicMock()
    res_count.scalar.return_value = 1

    mock_db.execute.side_effect = [res_paper, res_vote, res_count]

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            cookies={"infall_session": session_id},
            headers={"X-CSRF-Token": csrf_token},
        ) as client:
            res = await client.post("/papers/2401.0001/vote")
            assert res.status_code == 200
            data = res.json()
            assert data["voted"] is True
            assert data["vote_count"] == 1
            mock_db.add.assert_called_once()
            mock_db.commit.assert_called_once()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_vote_toggle_off(fake_redis: FakeRedis) -> None:
    """Voting when previously voted removes the vote and returns voted=False."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    mock_db = AsyncMock()
    mock_db.commit = AsyncMock()

    # 1st query: paper lookup -> found paper with id=10
    res_paper = MagicMock()
    res_paper.first.return_value = (10,)

    # 2nd query: existing vote check -> found existing vote (id=99,)
    res_vote = MagicMock()
    res_vote.first.return_value = (99,)

    # 3rd query: execute delete statement
    res_delete = MagicMock()

    # 4th query: count votes -> 0
    res_count = MagicMock()
    res_count.scalar.return_value = 0

    mock_db.execute.side_effect = [res_paper, res_vote, res_delete, res_count]

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            cookies={"infall_session": session_id},
            headers={"X-CSRF-Token": csrf_token},
        ) as client:
            res = await client.post("/papers/2401.0001/vote")
            assert res.status_code == 200
            data = res.json()
            assert data["voted"] is False
            assert data["vote_count"] == 0
            mock_db.commit.assert_called_once()
    finally:
        app.dependency_overrides.clear()
