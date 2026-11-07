"""GitHub OAuth authentication routes."""

import os
import urllib.parse
from typing import Annotated

import httpx
import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from infall_api.auth import (
    AuthenticatedUser,
    clear_session_cookies,
    create_session,
    delete_session,
    get_current_user,
    set_session_cookies,
    store_oauth_state,
    validate_and_consume_oauth_state,
)
from infall_api.database import get_db
from infall_api.models import User
from infall_api.redis_client import get_redis
from infall_api.schemas import CurrentUserResponse

router = APIRouter(prefix="/auth", tags=["auth"])

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_ACCESS_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_USER_API_URL = "https://api.github.com/user"


def get_github_client_id() -> str:
    return os.environ.get("GITHUB_CLIENT_ID", "")


def get_github_client_secret() -> str:
    return os.environ.get("GITHUB_CLIENT_SECRET", "")


def get_github_callback_url() -> str:
    return os.environ.get("GITHUB_CALLBACK_URL", "http://localhost:8000/auth/callback")


def get_frontend_url() -> str:
    return os.environ.get("FRONTEND_URL", "http://localhost:3000")


def is_cookie_secure() -> bool:
    return os.environ.get("COOKIE_SECURE", "false").lower() == "true"


def sanitize_redirect_url(redirect_url: str | None, frontend_url: str) -> str:
    """Ensure redirect URL is safe to prevent open redirect vulnerabilities."""
    if not redirect_url:
        return "/"
    # Allow safe relative paths
    if redirect_url.startswith("/") and not redirect_url.startswith("//"):
        return redirect_url
    # Allow same frontend host
    if redirect_url.startswith(frontend_url):
        return redirect_url
    return "/"


@router.get("/login")
async def login(
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
    redirect_url: str = Query(default="/"),
) -> RedirectResponse:
    """Initiate GitHub OAuth login flow."""
    client_id = get_github_client_id()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub OAuth is not configured on this server",
        )

    safe_redirect = sanitize_redirect_url(redirect_url, get_frontend_url())
    import secrets

    state = secrets.token_urlsafe(32)
    await store_oauth_state(redis, state, safe_redirect)

    params = {
        "client_id": client_id,
        "redirect_uri": get_github_callback_url(),
        "scope": "read:user",
        "state": state,
    }
    target_url = f"{GITHUB_AUTHORIZE_URL}?{urllib.parse.urlencode(params)}"
    return RedirectResponse(url=target_url, status_code=status.HTTP_302_FOUND)


@router.get("/callback")
async def callback(
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> RedirectResponse:
    """Handle GitHub OAuth callback, exchange token, upsert user, and create session."""
    if error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"GitHub OAuth error: {error}",
        )

    if not code or not state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing OAuth code or state parameter",
        )

    # Validate and consume one-time state token
    redirect_path = await validate_and_consume_oauth_state(redis, state)
    if not redirect_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OAuth state",
        )

    client_id = get_github_client_id()
    client_secret = get_github_client_secret()
    callback_url = get_github_callback_url()

    # Exchange code for access token
    async with httpx.AsyncClient(timeout=10.0) as client:
        token_res = await client.post(
            GITHUB_ACCESS_TOKEN_URL,
            headers={"Accept": "application/json"},
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "code": code,
                "redirect_uri": callback_url,
            },
        )
        if token_res.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to exchange OAuth code with GitHub",
            )
        token_data = token_res.json()
        access_token = token_data.get("access_token")
        if not access_token:
            error_desc = token_data.get("error_description", "No access token in response")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"GitHub OAuth error: {error_desc}",
            )

        # Fetch GitHub user profile
        user_res = await client.get(
            GITHUB_USER_API_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "User-Agent": "InFall-App",
                "Accept": "application/json",
            },
        )
        if user_res.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to fetch user profile from GitHub",
            )
        user_data = user_res.json()
        github_id = str(user_data.get("id"))
        github_username = str(user_data.get("login"))

    if not github_id or not github_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Incomplete user profile from GitHub",
        )

    # Upsert user in Postgres
    stmt = select(User).where(
        User.oauth_provider == "github",
        User.oauth_subject == github_id,
    )
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            oauth_provider="github",
            oauth_subject=github_id,
            username=github_username,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
    else:
        if user.username != github_username:
            user.username = github_username
            await db.commit()

    # Create server-side session in Redis
    session_id, csrf_token = await create_session(redis, user.id, user.username)

    frontend_base = get_frontend_url().rstrip("/")
    if redirect_path.startswith("/"):
        final_url = f"{frontend_base}{redirect_path}"
    else:
        final_url = redirect_path

    response = RedirectResponse(url=final_url, status_code=status.HTTP_302_FOUND)
    set_session_cookies(response, session_id, csrf_token, secure=is_cookie_secure())
    return response


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
) -> dict[str, str]:
    """Log out current user by destroying session in Redis and clearing cookies."""
    session_id = request.cookies.get("infall_session")
    if session_id:
        await delete_session(redis, session_id)
    clear_session_cookies(response)
    return {"status": "ok"}


@router.get("/me", response_model=CurrentUserResponse)
async def get_current_user_info(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> CurrentUserResponse:
    """Return authenticated user info."""
    return CurrentUserResponse(
        id=user.id,
        username=user.username,
        logged_in=True,
    )
