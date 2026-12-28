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
from infall_api.routes.auth import (
    allocate_username,
    sanitize_redirect_url,
    username_base_from_name,
)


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

    async def getdel(self, key: str) -> str | None:
        return self.store.pop(key, None)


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
    mock_result.first.return_value = None  # username not taken
    db.execute.return_value = mock_result
    db.commit = AsyncMock()
    async def refresh_user(u: User) -> None:
        u.id = 42
    db.refresh = AsyncMock(side_effect=refresh_user)
    return db


@pytest.mark.asyncio
async def test_auth_login_unconfigured(fake_redis: FakeRedis) -> None:
    """When GOOGLE_CLIENT_ID is not configured, /auth/login returns 503."""
    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_redis] = override_redis
    try:
        with patch.dict("os.environ", {"GOOGLE_CLIENT_ID": ""}):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                res = await client.get("/auth/login", follow_redirects=False)
                assert res.status_code == 302
                assert res.headers["location"].endswith("/login/error?reason=not_configured")
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_auth_login_redirect(fake_redis: FakeRedis) -> None:
    """When GOOGLE_CLIENT_ID is set, /auth/login stores state and redirects to Google."""
    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_redis] = override_redis
    try:
        with patch.dict(
            "os.environ",
            {
                "GOOGLE_CLIENT_ID": "test_client_id",
                "GOOGLE_CALLBACK_URL": "http://localhost:8000/auth/callback",
            },
        ):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                res = await client.get("/auth/login?redirect_url=/papers/2401.0001", follow_redirects=False)
                assert res.status_code == 302
                location = res.headers["location"]
                assert "https://accounts.google.com/o/oauth2/v2/auth" in location
                assert "client_id=test_client_id" in location
                assert "redirect_uri=http%3A%2F%2Flocalhost%3A8000%2Fauth%2Fcallback" in location
                assert "state=" in location
                assert "scope=openid+email+profile" in location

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
        with patch.dict("os.environ", {"GOOGLE_CLIENT_ID": "test_client_id"}):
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
    """Missing code or state sends the browser to the login error page."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/auth/callback", follow_redirects=False)
        assert res.status_code == 302
        assert res.headers["location"].endswith("/login/error?reason=invalid_request")


@pytest.mark.asyncio
async def test_auth_callback_invalid_state(fake_redis: FakeRedis) -> None:
    """Invalid or expired OAuth state returns 400 Bad Request."""
    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_redis] = override_redis
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get(
                "/auth/callback?code=mock_code&state=nonexistent_state", follow_redirects=False
            )
            assert res.status_code == 302
            assert res.headers["location"].endswith("/login/error?reason=invalid_state")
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
    mock_token_response.json.return_value = {"access_token": "ya29.mock_token_12345"}

    mock_user_response = MagicMock(status_code=200)
    mock_user_response.json.return_value = {
        "sub": "1234567890",
        "email": "testuser@example.com",
        "name": "Test User",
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
                    "GOOGLE_CLIENT_ID": "test_id",
                    "GOOGLE_CLIENT_SECRET": "test_secret",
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
                # Handle comes from the display name, never from the email address.
                assert session_data["username"] == "test-user"
                assert "testuser" not in session_data["username"]
                assert "example.com" not in res.text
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

@pytest.mark.parametrize(
    ("target", "expected"),
    [
        (None, "/"),
        ("", "/"),
        ("/papers/2401.0001", "/papers/2401.0001"),
        ("//evil.com/x", "/"),
        ("/\\evil.com", "/"),
        ("https://evil.com", "/"),
        ("http://localhost:3000.evil.com/x", "/"),
        ("http://localhost:3000@evil.com/x", "/"),
        ("javascript:alert(1)", "/"),
        ("http://localhost:3000/papers/1", "http://localhost:3000/papers/1"),
    ],
)
def test_sanitize_redirect_url(target: str | None, expected: str) -> None:
    """Only site-relative paths or exact frontend-origin URLs survive."""
    assert sanitize_redirect_url(target, "http://localhost:3000") == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Test User", "test-user"),
        ("  Ada   Lovelace!! ", "ada-lovelace"),
        ("Zoë Ñúñez", "zoe-nunez"),
        ("李雷", "reader"),
        ("", "reader"),
        (None, "reader"),
        ("!!!", "reader"),
        ("x" * 80, "x" * 30),
    ],
)
def test_username_base_from_name(name: str | None, expected: str) -> None:
    assert username_base_from_name(name) == expected


@pytest.mark.asyncio
async def test_allocate_username_is_bounded_when_everything_is_taken() -> None:
    """Even if every lookup says 'taken', allocation finishes with a random suffix."""
    taken = MagicMock()
    taken.first.return_value = (1,)
    db = AsyncMock()
    db.execute.return_value = taken

    username = await allocate_username(db, "ada")

    assert username.startswith("ada-")
    assert len(username) == len("ada-") + 8  # token_hex(4)
    assert db.execute.await_count == 1 + 5  # base + bounded suffix attempts


@pytest.mark.asyncio
async def test_auth_callback_existing_user_keeps_username(fake_redis: FakeRedis) -> None:
    """Returning users keep their handle even if their Google display name changed."""
    fake_redis.store["oauth_state:s1"] = "/"
    existing = User(id=7, oauth_provider="google", oauth_subject="sub-7", username="ada-1234")
    found = MagicMock()
    found.scalar_one_or_none.return_value = existing
    db = AsyncMock()
    db.add = MagicMock()
    db.execute.return_value = found

    token = MagicMock(status_code=200)
    token.json.return_value = {"access_token": "tok"}
    profile = MagicMock(status_code=200)
    profile.json.return_value = {"sub": "sub-7", "name": "Someone Else"}
    http = AsyncMock()
    http.post.return_value = token
    http.get.return_value = profile
    ctx = AsyncMock()
    ctx.__aenter__.return_value = http

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        with patch("infall_api.routes.auth.httpx.AsyncClient", return_value=ctx):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                res = await c.get("/auth/callback?code=c&state=s1", follow_redirects=False)
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 302
    db.add.assert_not_called()
    db.commit.assert_not_called()
    session = json.loads(next(v for k, v in fake_redis.store.items() if k.startswith("session:")))
    assert session["username"] == "ada-1234"


@pytest.mark.asyncio
async def test_auth_callback_provider_failure_redirects(fake_redis: FakeRedis) -> None:
    """A failed token exchange lands on the error page and creates no session."""
    fake_redis.store["oauth_state:s2"] = "/"
    token = MagicMock(status_code=401)
    http = AsyncMock()
    http.post.return_value = token
    ctx = AsyncMock()
    ctx.__aenter__.return_value = http

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_redis] = override_redis
    try:
        with patch("infall_api.routes.auth.httpx.AsyncClient", return_value=ctx):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                res = await c.get("/auth/callback?code=c&state=s2", follow_redirects=False)
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 302
    assert res.headers["location"].endswith("/login/error?reason=provider_error")
    assert not any(k.startswith("session:") for k in fake_redis.store)
    assert "oauth_state:s2" not in fake_redis.store  # state is single-use even on failure


@pytest.mark.asyncio
async def test_auth_callback_user_denied() -> None:
    """Cancelling on Google's consent screen maps to reason=denied."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        res = await c.get("/auth/callback?error=access_denied", follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["location"].endswith("/login/error?reason=denied")
