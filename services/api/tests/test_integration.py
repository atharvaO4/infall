"""Integration tests for InFall API endpoints against real database."""

from collections.abc import AsyncGenerator
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from infall_api.database import get_database_url, get_db
from infall_api.main import app

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
async def override_db_dependency() -> AsyncGenerator[None, None]:
    """Provide a fresh NullPool database session per test to avoid event loop conflicts with asyncpg."""
    engine = create_async_engine(get_database_url(), poolclass=NullPool)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    async def _get_test_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_db] = _get_test_db
    yield
    app.dependency_overrides.pop(get_db, None)
    await engine.dispose()


@pytest.fixture
async def real_redis() -> AsyncGenerator[any, None]:
    """Provide a fresh Redis client per test loop."""
    import redis.asyncio as aioredis
    from infall_api.redis_client import get_redis, get_redis_url

    client = aioredis.from_url(get_redis_url(), decode_responses=True, socket_timeout=5.0)

    async def _get_test_redis() -> AsyncGenerator[aioredis.Redis, None]:
        yield client

    app.dependency_overrides[get_redis] = _get_test_redis
    try:
        yield client
    finally:
        app.dependency_overrides.pop(get_redis, None)
        await client.aclose()



@pytest.mark.asyncio
async def test_api_list_papers_real_db() -> None:
    """Test GET /papers against the real running database."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Test hot sort
        response_hot = await client.get("/papers?sort=hot&limit=10")
        assert response_hot.status_code == 200
        data_hot = response_hot.json()
        assert "items" in data_hot
        assert "total" in data_hot
        assert data_hot["sort"] == "hot"

        # Test new sort
        response_new = await client.get("/papers?sort=new&limit=10")
        assert response_new.status_code == 200
        data_new = response_new.json()
        assert "items" in data_new
        assert data_new["sort"] == "new"

        # If papers are present, test detail endpoint
        if data_hot["items"]:
            paper_sample = data_hot["items"][0]
            arxiv_id = paper_sample["arxiv_id"]

            detail_resp = await client.get(f"/papers/{arxiv_id}")
            assert detail_resp.status_code == 200
            detail_data = detail_resp.json()
            assert detail_data["arxiv_id"] == arxiv_id
            assert "abstract" in detail_data
            assert "authors" in detail_data
            assert "categories" in detail_data
            assert "submitted_date" in detail_data
            assert "vote_count" in detail_data
            assert "comment_count" in detail_data


@pytest.mark.asyncio
async def test_api_get_paper_not_found_real_db() -> None:
    """Test GET /papers/{arxiv_id} with nonexistent ID against real database."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/papers/definitely_not_a_valid_arxiv_id_12345")
        assert response.status_code == 404


@pytest.mark.asyncio
async def test_auth_session_lifecycle_real_redis(real_redis: Any) -> None:
    """Test session creation, /me check, and logout against real Redis."""
    from infall_api.auth import create_session

    session_id, _ = await create_session(real_redis, user_id=999, username="integration_tester")

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        cookies={"infall_session": session_id},
    ) as client:
        # Check /me with valid session
        me_resp = await client.get("/me")
        assert me_resp.status_code == 200
        assert me_resp.json()["username"] == "integration_tester"

        # Logout
        logout_resp = await client.post("/auth/logout")
        assert logout_resp.status_code == 200
        assert logout_resp.json() == {"status": "ok"}

        # Verify session is deleted in real Redis
        session_val = await real_redis.get(f"session:{session_id}")
        assert session_val is None

    # Verify subsequent /me returns 401
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        cookies={"infall_session": session_id},
    ) as client:
        unauth_resp = await client.get("/me")
        assert unauth_resp.status_code == 401


@pytest.mark.asyncio
async def test_auth_oauth_callback_real_db_and_redis(real_redis: Any) -> None:
    """Test OAuth callback creating a user in real Postgres and session in real Redis."""
    from unittest.mock import AsyncMock, MagicMock, patch
    from infall_api.auth import store_oauth_state

    test_state = "integration_test_state_xyz"
    await store_oauth_state(real_redis, test_state, "/feed")

    mock_token_resp = MagicMock(status_code=200)
    mock_token_resp.json.return_value = {"access_token": "gho_integration_fake_token"}

    mock_user_resp = MagicMock(status_code=200)
    mock_user_resp.json.return_value = {"id": 1234567, "login": "real_db_user"}

    mock_client = AsyncMock()
    mock_client.post.return_value = mock_token_resp
    mock_client.get.return_value = mock_user_resp
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = mock_client
    mock_ctx.__aexit__.return_value = None

    transport = ASGITransport(app=app)
    with (
        patch.dict(
            "os.environ",
            {
                "GITHUB_CLIENT_ID": "mock_client_id",
                "GITHUB_CLIENT_SECRET": "mock_client_secret",
                "FRONTEND_URL": "http://localhost:3000",
            },
        ),
        patch("infall_api.routes.auth.httpx.AsyncClient", return_value=mock_ctx),
    ):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            callback_resp = await client.get(
                f"/auth/callback?code=mock_code&state={test_state}",
                follow_redirects=False,
            )
            assert callback_resp.status_code == 302
            assert callback_resp.headers["location"] == "http://localhost:3000/feed"

            # Check cookies were set
            set_cookies = callback_resp.headers.get_list("set-cookie")
            session_cookie = [c for c in set_cookies if "infall_session=" in c]
            assert len(session_cookie) == 1
            session_id = session_cookie[0].split(";")[0].split("=")[1]

            # Verify session data in real Redis
            redis_data = await real_redis.get(f"session:{session_id}")
            assert redis_data is not None
            assert "real_db_user" in redis_data

