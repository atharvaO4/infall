"""Authentication and session management for InFall API."""

import json
import secrets
from dataclasses import dataclass
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import Depends, HTTPException, Request, Response, status

from infall_api.redis_client import get_redis

SESSION_COOKIE_NAME = "infall_session"
CSRF_COOKIE_NAME = "infall_csrf"
CSRF_HEADER_NAME = "x-csrf-token"
SESSION_TTL_SECONDS = 7 * 24 * 3600  # 7 days
OAUTH_STATE_TTL_SECONDS = 600  # 10 minutes


@dataclass(frozen=True)
class AuthenticatedUser:
    """Represents an authenticated user loaded from session."""

    id: int
    username: str
    csrf_token: str


async def create_session(redis: aioredis.Redis, user_id: int, username: str) -> tuple[str, str]:
    """Create a new server-side session in Redis and return (session_id, csrf_token)."""
    session_id = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)

    session_data = {
        "user_id": user_id,
        "username": username,
        "csrf_token": csrf_token,
    }

    key = f"session:{session_id}"
    await redis.set(key, json.dumps(session_data), ex=SESSION_TTL_SECONDS)
    return session_id, csrf_token


async def get_session(redis: aioredis.Redis, session_id: str) -> AuthenticatedUser | None:
    """Retrieve session data for a given session ID."""
    key = f"session:{session_id}"
    raw = await redis.get(key)
    if not raw:
        return None

    try:
        data = json.loads(raw)
        return AuthenticatedUser(
            id=int(data["user_id"]),
            username=str(data["username"]),
            csrf_token=str(data["csrf_token"]),
        )
    except (json.JSONDecodeError, KeyError, ValueError):
        return None


async def delete_session(redis: aioredis.Redis, session_id: str) -> None:
    """Delete a session from Redis."""
    key = f"session:{session_id}"
    await redis.delete(key)


async def store_oauth_state(redis: aioredis.Redis, state: str, redirect_url: str) -> None:
    """Store an OAuth state token with its intended redirect URL."""
    key = f"oauth_state:{state}"
    await redis.set(key, redirect_url, ex=OAUTH_STATE_TTL_SECONDS)


async def validate_and_consume_oauth_state(redis: aioredis.Redis, state: str) -> str | None:
    """Validate and atomically consume an OAuth state token. Returns redirect_url if valid."""
    key = f"oauth_state:{state}"
    # Redis GETDEL (atomically get and delete)
    val = await redis.get(key)
    if val is not None:
        await redis.delete(key)
        return str(val)
    return None


def set_session_cookies(
    response: Response,
    session_id: str,
    csrf_token: str,
    secure: bool = False,
) -> None:
    """Set httpOnly session cookie and accessible CSRF cookie."""
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_id,
        httponly=True,
        samesite="lax",
        secure=secure,
        max_age=SESSION_TTL_SECONDS,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,  # JavaScript must read this to include in headers
        samesite="lax",
        secure=secure,
        max_age=SESSION_TTL_SECONDS,
        path="/",
    )


def clear_session_cookies(response: Response) -> None:
    """Clear session and CSRF cookies on logout."""
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")


async def get_current_user_optional(
    request: Request,
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
) -> AuthenticatedUser | None:
    """Extract authenticated user from session cookie if present and valid."""
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_id:
        return None
    return await get_session(redis, session_id)


async def get_current_user(
    user: Annotated[AuthenticatedUser | None, Depends(get_current_user_optional)],
) -> AuthenticatedUser:
    """Require an authenticated user. Raises 401 if unauthenticated."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return user


async def require_csrf(
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> None:
    """Verify CSRF token on state-changing requests against the session token."""
    csrf_header = request.headers.get(CSRF_HEADER_NAME)
    if not csrf_header or not secrets.compare_digest(csrf_header, user.csrf_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token",
        )
