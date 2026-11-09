"""Unit tests for authentication and session endpoints (no Docker or network required)."""

from collections.abc import AsyncGenerator
import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from infall_api.auth import AuthenticatedUser, create_session, get_current_user, get_session
from infall_api.database import get_db
from infall_api.main import app
from infall_api.models import User
from infall_api.redis_client import get_redis


class FakeRedis:
    """In-memory Redis fake for unit tests."""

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


@pytest.fixture
def fake_db() -> AsyncMock:
    db = AsyncMock()
    db.add = MagicMock()
    # Mock user query result (None by default to trigger user creation)
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    db.execute.return_value = mock_result
    db.commit = AsyncMock()
    async def refresh_user(u: User) -> None:
        u.id = 42
    db.refresh = AsyncMock(side_effect=refresh_user)
    return db


@pytest.mark.asyncio
async def test_auth_login_unconfigured(fake_redis: FakeRedis) -> None:
    """When GITHUB_CLIENT_ID is not configured, /auth/login returns 503."""
    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_redis] = override_redis
    try:
        with patch.dict("os.environ", {"GITHUB_CLIENT_ID": ""}):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                res = await client.get("/auth/login", follow_redirects=False)
                assert res.status_code == 503
                assert "not configured" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_auth_login_redirect(fake_redis: FakeRedis) -> None:
    """When GITHUB_CLIENT_ID is set, /auth/login stores state and redirects to GitHub."""
    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_redis] = override_redis
    try:
        with patch.dict(
            "os.environ",
            {
                "GITHUB_CLIENT_ID": "test_client_id",
                "GITHUB_CALLBACK_URL": "http://localhost:8000/auth/callback",
            },
        ):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                res = await client.get("/auth/login?redirect_url=/papers/2401.0001", follow_redirects=False)
                assert res.status_code == 302
                location = res.headers["location"]
                assert "https://github.com/login/oauth/authorize" in location
                assert "client_id=test_client_id" in location
                assert "redirect_uri=http%3A%2F%2Flocalhost%3A8000%2Fauth%2Fcallback" in location
                assert "state=" in location

                # Verify state was stored in Redis
                assert len(fake_redis.store) == 1
                stored_key = next(iter(fake_redis.store))
                assert stored_key.startswith("oauth_state:")
                assert fake_redis.store[stored_key] == "/papers/2401.0001"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_auth_login_prevents_open_redirect(fake_redis: FakeRedis) -> None:
    """External redirect_url values are sanitized to '/' to prevent open redirects."""
    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_redis] = override_redis
    try:
        with patch.dict("os.environ", {"GITHUB_CLIENT_ID": "test_client_id"}):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                res = await client.get("/auth/login?redirect_url=https://evil.com", follow_redirects=False)
                assert res.status_code == 302
                stored_key = next(iter(fake_redis.store))
                assert fake_redis.store[stored_key] == "/"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_auth_callback_missing_params() -> None:
    """Missing code or state returns 400 Bad Request."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/auth/callback")
        assert res.status_code == 400
        assert "Missing" in res.json()["detail"]


@pytest.mark.asyncio
async def test_auth_callback_invalid_state(fake_redis: FakeRedis) -> None:
    """Invalid or expired OAuth state returns 400 Bad Request."""
    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_redis] = override_redis
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get("/auth/callback?code=mock_code&state=nonexistent_state")
            assert res.status_code == 400
            assert "Invalid or expired" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_auth_callback_success(fake_redis: FakeRedis, fake_db: AsyncMock) -> None:
    """Successful OAuth callback exchanges token, upserts user, creates session, sets cookies."""
    # Pre-populate state in Redis
    fake_redis.store["oauth_state:valid_state"] = "/papers/test.123"

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield fake_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db

    mock_token_response = MagicMock(status_code=200)
    mock_token_response.json.return_value = {"access_token": "gho_mock_token_12345"}

    mock_user_response = MagicMock(status_code=200)
    mock_user_response.json.return_value = {
        "id": 998877,
        "login": "testuser",
    }

    mock_http_client = AsyncMock()
    mock_http_client.post.return_value = mock_token_response
    mock_http_client.get.return_value = mock_user_response
    mock_client_context = AsyncMock()
    mock_client_context.__aenter__.return_value = mock_http_client
    mock_client_context.__aexit__.return_value = None

    try:
        with (
            patch.dict(
                "os.environ",
                {
                    "GITHUB_CLIENT_ID": "test_id",
                    "GITHUB_CLIENT_SECRET": "test_secret",
                    "FRONTEND_URL": "http://localhost:3000",
                },
            ),
            patch("infall_api.routes.auth.httpx.AsyncClient", return_value=mock_client_context),
        ):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                res = await client.get(
                    "/auth/callback?code=good_code&state=valid_state",
                    follow_redirects=False,
                )
                assert res.status_code == 302
                assert res.headers["location"] == "http://localhost:3000/papers/test.123"

                # Verify state was consumed (removed from Redis)
                assert "oauth_state:valid_state" not in fake_redis.store

                # Verify session cookies were set
                set_cookie_headers = res.headers.get_list("set-cookie")
                assert any("infall_session=" in c for c in set_cookie_headers)
                assert any("infall_csrf=" in c for c in set_cookie_headers)
                assert any("HttpOnly" in c for c in set_cookie_headers if "infall_session" in c)

                # Verify session was created in Redis
                session_keys = [k for k in fake_redis.store if k.startswith("session:")]
                assert len(session_keys) == 1
                session_data = json.loads(fake_redis.store[session_keys[0]])
                assert session_data["username"] == "testuser"
                assert "csrf_token" in session_data
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_me_unauthenticated() -> None:
    """GET /me returns 401 when no session cookie is provided."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/me")
        assert res.status_code == 401
        assert "Authentication required" in res.json()["detail"]


@pytest.mark.asyncio
async def test_me_authenticated(fake_redis: FakeRedis) -> None:
    """GET /me returns user info when session cookie is valid."""
    session_id, _ = await create_session(fake_redis, user_id=1, username="researcher1")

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
            res = await client.get("/me")
            assert res.status_code == 200
            data = res.json()
            assert data["id"] == 1
            assert data["username"] == "researcher1"
            assert data["logged_in"] is True
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_logout(fake_redis: FakeRedis) -> None:
    """POST /auth/logout deletes session from Redis and clears cookies."""
    session_id, _ = await create_session(fake_redis, user_id=1, username="researcher1")
    assert f"session:{session_id}" in fake_redis.store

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
            res = await client.post("/auth/logout")
            assert res.status_code == 200
            assert res.json() == {"status": "ok"}

            # Session destroyed in Redis
            assert f"session:{session_id}" not in fake_redis.store

            # Cookies cleared (max-age=0 or deleted)
            set_cookies = res.headers.get_list("set-cookie")
            assert any('infall_session=""' in c or "max-age=0" in c.lower() for c in set_cookies)
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_require_csrf_protection(fake_redis: FakeRedis) -> None:
    """CSRF protection verifies X-CSRF-Token header against session csrf_token."""
    from fastapi import Depends, Request
    from infall_api.auth import require_csrf

    # Create a temporary test route on app using require_csrf
    @app.post("/test-csrf-protected")
    async def csrf_protected_route(_: None = Depends(require_csrf)) -> dict[str, str]:
        return {"status": "protected_success"}

    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="researcher1")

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
            # 1. Request without X-CSRF-Token header -> 403 Forbidden
            res = await client.post("/test-csrf-protected")
            assert res.status_code == 403
            assert "CSRF token" in res.json()["detail"]

            # 2. Request with invalid X-CSRF-Token header -> 403 Forbidden
            res = await client.post(
                "/test-csrf-protected",
                headers={"X-CSRF-Token": "invalid_csrf_token"},
            )
            assert res.status_code == 403
            assert "CSRF token" in res.json()["detail"]

            # 3. Request with valid X-CSRF-Token header -> 200 OK
            res = await client.post(
                "/test-csrf-protected",
                headers={"X-CSRF-Token": csrf_token},
            )
            assert res.status_code == 200
            assert res.json() == {"status": "protected_success"}
    finally:
        app.dependency_overrides.clear()

