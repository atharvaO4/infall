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
async def direct_db() -> AsyncGenerator[AsyncSession, None]:
    """Provide a direct NullPool db session for test setup/teardown."""
    engine = create_async_engine(get_database_url(), poolclass=NullPool)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as session:
        yield session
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


@pytest.mark.asyncio
async def test_votes_toggle_real_db(real_redis: Any, direct_db: AsyncSession) -> None:
    """Test vote toggle on/off and user_has_voted against real Postgres and Redis."""
    import uuid
    from infall_api.auth import create_session
    from infall_api.models import User

    # 1. Create test user in DB and session in Redis with unique oauth_subject
    unique_sub = f"voter_{uuid.uuid4().hex[:12]}"
    test_user = User(
        oauth_provider="github",
        oauth_subject=unique_sub,
        username="voter_alice",
    )
    direct_db.add(test_user)
    await direct_db.commit()
    await direct_db.refresh(test_user)
    user_id = test_user.id

    session_id, csrf_token = await create_session(real_redis, user_id=user_id, username="voter_alice")

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        cookies={"infall_session": session_id},
    ) as client:
        # Fetch a paper from the database
        list_resp = await client.get("/papers?limit=1")
        assert list_resp.status_code == 200
        papers_data = list_resp.json()["items"]
        assert len(papers_data) > 0
        arxiv_id = papers_data[0]["arxiv_id"]
        initial_votes = papers_data[0]["vote_count"]

        # 2. Toggle vote ON
        vote_on_resp = await client.post(
            f"/papers/{arxiv_id}/vote",
            headers={"X-CSRF-Token": csrf_token},
        )
        assert vote_on_resp.status_code == 200
        vote_data = vote_on_resp.json()
        assert vote_data["voted"] is True
        assert vote_data["vote_count"] == initial_votes + 1

        # 3. Check paper detail reflects user_has_voted=True
        detail_resp = await client.get(f"/papers/{arxiv_id}")
        assert detail_resp.status_code == 200
        assert detail_resp.json()["user_has_voted"] is True

        # 4. Toggle vote OFF
        vote_off_resp = await client.post(
            f"/papers/{arxiv_id}/vote",
            headers={"X-CSRF-Token": csrf_token},
        )
        assert vote_off_resp.status_code == 200
        assert vote_off_resp.json()["voted"] is False
        assert vote_off_resp.json()["vote_count"] == initial_votes

        # 5. Check paper detail reflects user_has_voted=False
        detail_resp2 = await client.get(f"/papers/{arxiv_id}")
        assert detail_resp2.status_code == 200
        assert detail_resp2.json()["user_has_voted"] is False


@pytest.mark.asyncio
async def test_comments_lifecycle_real_db(real_redis: Any, direct_db: AsyncSession) -> None:
    """Test creating, listing, and deleting comments against real Postgres and Redis."""
    import uuid
    from infall_api.auth import create_session
    from infall_api.models import User

    # Create two test users in DB
    user_a = User(
        oauth_provider="github",
        oauth_subject=f"author_a_{uuid.uuid4().hex[:12]}",
        username="commenter_a",
    )
    user_b = User(
        oauth_provider="github",
        oauth_subject=f"author_b_{uuid.uuid4().hex[:12]}",
        username="commenter_b",
    )
    direct_db.add_all([user_a, user_b])
    await direct_db.commit()
    await direct_db.refresh(user_a)
    await direct_db.refresh(user_b)
    user_a_id = user_a.id
    user_b_id = user_b.id

    session_a, csrf_a = await create_session(real_redis, user_id=user_a_id, username="commenter_a")
    session_b, csrf_b = await create_session(real_redis, user_id=user_b_id, username="commenter_b")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as anon_client:
        list_resp = await anon_client.get("/papers?limit=1")
        arxiv_id = list_resp.json()["items"][0]["arxiv_id"]

    # 1. User A posts a comment
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        cookies={"infall_session": session_a},
    ) as client_a:
        post_resp = await client_a.post(
            f"/papers/{arxiv_id}/comments",
            headers={"X-CSRF-Token": csrf_a},
            json={"body": "Real integration test comment by User A."},
        )
        assert post_resp.status_code == 201
        created_comment = post_resp.json()
        comment_id = created_comment["id"]
        assert created_comment["username"] == "commenter_a"
        assert created_comment["is_own"] is True

    # 2. User B lists comments (sees is_own=False)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        cookies={"infall_session": session_b},
    ) as client_b:
        list_b_resp = await client_b.get(f"/papers/{arxiv_id}/comments")
        assert list_b_resp.status_code == 200
        comments_b = list_b_resp.json()["comments"]
        matching_b = [c for c in comments_b if c["id"] == comment_id]
        assert len(matching_b) == 1
        assert matching_b[0]["is_own"] is False

        # 3. User B attempts to delete User A's comment -> 403
        del_b_resp = await client_b.delete(
            f"/comments/{comment_id}",
            headers={"X-CSRF-Token": csrf_b},
        )
        assert del_b_resp.status_code == 403

    # 4. User A deletes own comment -> 204
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        cookies={"infall_session": session_a},
    ) as client_a:
        del_a_resp = await client_a.delete(
            f"/comments/{comment_id}",
            headers={"X-CSRF-Token": csrf_a},
        )
        assert del_a_resp.status_code == 204

    # 5. Verify comment is gone
    async with AsyncClient(transport=transport, base_url="http://test") as anon_client:
        list_after_resp = await anon_client.get(f"/papers/{arxiv_id}/comments")
        assert list_after_resp.status_code == 200
        comments_after = list_after_resp.json()["comments"]
        assert all(c["id"] != comment_id for c in comments_after)



