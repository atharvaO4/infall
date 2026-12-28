"""Unit tests for paper summarization routes (requires no Docker or network)."""

from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from infall_api.auth import create_session
from infall_api.database import get_db
from infall_api.main import app
from infall_api.models import Paper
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
async def test_summarize_unauthenticated() -> None:
    """Summarizing without authentication returns 401."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/papers/2401.0001/summarize")
        assert res.status_code == 401


@pytest.mark.asyncio
async def test_summarize_missing_csrf(fake_redis: FakeRedis) -> None:
    """Summarizing without CSRF token returns 403."""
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
            res = await client.post("/papers/2401.0001/summarize")
            assert res.status_code == 403
            assert "CSRF" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_summarize_rate_limit_exceeded(fake_redis: FakeRedis) -> None:
    """Returns 429 when user exceeds daily rate limit."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    mock_db = AsyncMock()
    mock_count_res = MagicMock()
    mock_count_res.scalar.return_value = 10  # equal to limit (10)
    mock_db.execute.return_value = mock_count_res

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
            res = await client.post("/papers/2401.0001/summarize")
            assert res.status_code == 429
            assert "Daily summarization limit reached" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_summarize_paper_not_found(fake_redis: FakeRedis) -> None:
    """Returns 404 when paper does not exist."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    mock_db = AsyncMock()
    # 1. Rate limit count check
    mock_count_res = MagicMock()
    mock_count_res.scalar.return_value = 0

    # 2. Paper lookup check -> not found
    mock_paper_res = MagicMock()
    mock_paper_res.scalar_one_or_none.return_value = None

    mock_db.execute.side_effect = [mock_count_res, mock_paper_res]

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
            res = await client.post("/papers/nonexistent/summarize")
            assert res.status_code == 404
            assert "not found" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_summarize_already_ready_cached(fake_redis: FakeRedis) -> None:
    """Returns cached summary immediately if paper is already ready."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    mock_db = AsyncMock()
    # 1. Rate limit count check
    mock_count_res = MagicMock()
    mock_count_res.scalar.return_value = 0

    # 2. Paper lookup -> ready paper
    paper = MagicMock(spec=Paper)
    paper.arxiv_id = "2401.0001"
    paper.summary_status = "ready"
    paper.hook = "Punchy hook"
    paper.summary = "Concise summary"

    mock_paper_res = MagicMock()
    mock_paper_res.scalar_one_or_none.return_value = paper

    mock_db.execute.side_effect = [mock_count_res, mock_paper_res]

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        with patch("infall_api.routes.summarize.publish_summarize_requested") as mock_pub:
            transport = ASGITransport(app=app)
            async with AsyncClient(
                transport=transport,
                base_url="http://test",
                cookies={"infall_session": session_id},
                headers={"X-CSRF-Token": csrf_token},
            ) as client:
                res = await client.post("/papers/2401.0001/summarize")
                assert res.status_code == 200
                data = res.json()
                assert data["summary_status"] == "ready"
                assert data["hook"] == "Punchy hook"
                assert data["summary"] == "Concise summary"
                mock_pub.assert_not_called()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_summarize_claim_win_publishes_event(fake_redis: FakeRedis) -> None:
    """Winning conditional claim updates status to pending and publishes event."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()

    # 1. Rate limit count check
    mock_count_res = MagicMock()
    mock_count_res.scalar.return_value = 0

    # 2. Paper lookup -> status none
    paper = MagicMock(spec=Paper)
    paper.id = 42
    paper.arxiv_id = "2401.0001"
    paper.summary_status = "none"
    paper.hook = None
    paper.summary = None

    mock_paper_res = MagicMock()
    mock_paper_res.scalar_one_or_none.return_value = paper

    # 3. Conditional UPDATE statement -> returns row (won claim)
    mock_claim_res = MagicMock()
    mock_claim_res.first.return_value = (42, "2401.0001", "pending")

    mock_db.execute.side_effect = [mock_count_res, mock_paper_res, mock_claim_res]

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        with patch("infall_api.routes.summarize.publish_summarize_requested") as mock_pub:
            transport = ASGITransport(app=app)
            async with AsyncClient(
                transport=transport,
                base_url="http://test",
                cookies={"infall_session": session_id},
                headers={"X-CSRF-Token": csrf_token},
            ) as client:
                res = await client.post("/papers/2401.0001/summarize")
                assert res.status_code == 200
                data = res.json()
                assert data["summary_status"] == "pending"
                assert data["message"] == "Summarization requested"

                # Check event was published
                mock_pub.assert_called_once()
                event_arg = mock_pub.call_args[0][0]
                assert event_arg.arxiv_id == "2401.0001"
                assert event_arg.user_id == 1
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_summarize_claim_lose_already_in_progress(fake_redis: FakeRedis) -> None:
    """Losing conditional claim returns existing pending status without publishing."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    mock_db = AsyncMock()

    # 1. Rate limit count check
    mock_count_res = MagicMock()
    mock_count_res.scalar.return_value = 0

    # 2. Paper lookup -> status pending
    paper = MagicMock(spec=Paper)
    paper.id = 42
    paper.arxiv_id = "2401.0001"
    paper.summary_status = "pending"
    paper.hook = None
    paper.summary = None

    mock_paper_res = MagicMock()
    mock_paper_res.scalar_one_or_none.return_value = paper

    # 3. Conditional UPDATE statement -> returns None (lost claim, already pending)
    mock_claim_res = MagicMock()
    mock_claim_res.first.return_value = None

    mock_db.execute.side_effect = [mock_count_res, mock_paper_res, mock_claim_res]

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        with patch("infall_api.routes.summarize.publish_summarize_requested") as mock_pub:
            transport = ASGITransport(app=app)
            async with AsyncClient(
                transport=transport,
                base_url="http://test",
                cookies={"infall_session": session_id},
                headers={"X-CSRF-Token": csrf_token},
            ) as client:
                res = await client.post("/papers/2401.0001/summarize")
                assert res.status_code == 200
                data = res.json()
                assert data["summary_status"] == "pending"
                assert data["message"] == "Summarization is already in progress"
                mock_pub.assert_not_called()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_summarize_publish_failure_releases_claim(fake_redis: FakeRedis) -> None:
    """If the event bus is down the claim is released, the request refunded, and 503 returned."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    mock_db = AsyncMock()
    mock_db.add = MagicMock()

    count_res = MagicMock()
    count_res.scalar.return_value = 0
    paper = MagicMock(spec=Paper)
    paper.id = 42
    paper.arxiv_id = "2401.0001"
    paper.summary_status = "none"
    paper_res = MagicMock()
    paper_res.scalar_one_or_none.return_value = paper
    claim_res = MagicMock()
    claim_res.first.return_value = (42, "2401.0001", "pending")
    release_res = MagicMock()
    mock_db.execute.side_effect = [count_res, paper_res, claim_res, release_res]

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        with patch(
            "infall_api.routes.summarize.publish_summarize_requested",
            side_effect=ConnectionError("bus down"),
        ):
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test",
                cookies={"infall_session": session_id},
                headers={"X-CSRF-Token": csrf_token},
            ) as client:
                res = await client.post("/papers/2401.0001/summarize")
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 503
    assert "bus down" not in res.text  # internal error text is not leaked
    release_sql = str(mock_db.execute.await_args_list[3].args[0])
    assert "UPDATE papers" in release_sql
    # The SummarizeRequest added for the claim is deleted again (refund).
    added = mock_db.add.call_args.args[0]
    mock_db.delete.assert_awaited_once_with(added)
    assert mock_db.commit.await_count == 2
