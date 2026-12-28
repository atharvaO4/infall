"""Google OAuth authentication routes."""

import os
import re
import secrets
import unicodedata
import urllib.parse
from typing import Annotated

import httpx
import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from infall_api.auth import (
    SESSION_COOKIE_NAME,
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

GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_ACCESS_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USER_API_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


def get_google_client_id() -> str:
    return os.environ.get("GOOGLE_CLIENT_ID", "")


def get_google_client_secret() -> str:
    return os.environ.get("GOOGLE_CLIENT_SECRET", "")


def get_google_callback_url() -> str:
    return os.environ.get("GOOGLE_CALLBACK_URL", "http://localhost:8000/auth/callback")


def get_frontend_url() -> str:
    return os.environ.get("FRONTEND_URL", "http://localhost:3000")


def is_cookie_secure() -> bool:
    return os.environ.get("COOKIE_SECURE", "false").lower() == "true"


def sanitize_redirect_url(redirect_url: str | None, frontend_url: str) -> str:
    """Return a redirect target that can only point at the frontend.

    Accepts site-relative paths and absolute URLs whose origin exactly matches the
    frontend origin. A plain prefix check is not enough: it would accept
    ``http://localhost:3000.evil.com``. Protocol-relative (``//host``) and
    backslash (``/\\host``) forms are rejected because browsers treat both as
    another host.
    """
    if not redirect_url:
        return "/"
    if redirect_url.startswith("/"):
        if redirect_url.startswith("//") or redirect_url.startswith("/\\"):
            return "/"
        return redirect_url
    target = urllib.parse.urlsplit(redirect_url)
    frontend = urllib.parse.urlsplit(frontend_url)
    if target.scheme in ("http", "https") and (target.scheme, target.netloc) == (
        frontend.scheme,
        frontend.netloc,
    ):
        return redirect_url
    return "/"


USERNAME_MAX_LENGTH = 30
USERNAME_FALLBACK = "reader"
USERNAME_SUFFIX_ATTEMPTS = 5


def login_error_redirect(reason: str) -> RedirectResponse:
    """Send the browser to the frontend's login error page with a fixed reason code."""
    query = urllib.parse.urlencode({"reason": reason})
    url = f"{get_frontend_url().rstrip('/')}/login/error?{query}"
    return RedirectResponse(url=url, status_code=status.HTTP_302_FOUND)


def username_base_from_name(display_name: str | None) -> str:
    """Derive a public handle from the provider display name.

    The email address is deliberately never used: it is private data and must not
    leak into public comment bylines.
    """
    # Fold accents ("Zoë" -> "zoe") before dropping anything outside [a-z0-9].
    ascii_name = unicodedata.normalize("NFKD", display_name or "").encode("ascii", "ignore")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.decode().lower()).strip("-")
    return slug[:USERNAME_MAX_LENGTH].rstrip("-") or USERNAME_FALLBACK


async def username_is_taken(db: AsyncSession, username: str) -> bool:
    result = await db.execute(select(User.id).where(User.username == username).limit(1))
    return result.first() is not None


async def allocate_username(db: AsyncSession, base: str) -> str:
    """Return a username not yet in use, trying the base first, then short suffixes.

    The number of lookups is bounded; the final fallback carries enough randomness
    that a collision is not a practical concern.
    """
    if not await username_is_taken(db, base):
        return base
    for _ in range(USERNAME_SUFFIX_ATTEMPTS):
        candidate = f"{base}-{secrets.randbelow(9000) + 1000}"
        if not await username_is_taken(db, candidate):
            return candidate
    return f"{base}-{secrets.token_hex(4)}"


@router.get("/login")
async def login(
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
    redirect_url: str = Query(default="/"),
) -> RedirectResponse:
    """Initiate Google OAuth login flow."""
    client_id = get_google_client_id()
    if not client_id:
        return login_error_redirect("not_configured")

    safe_redirect = sanitize_redirect_url(redirect_url, get_frontend_url())
    state = secrets.token_urlsafe(32)
    await store_oauth_state(redis, state, safe_redirect)

    params = {
        "client_id": client_id,
        "redirect_uri": get_google_callback_url(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
    }
    target_url = f"{GOOGLE_AUTHORIZE_URL}?{urllib.parse.urlencode(params)}"
    return RedirectResponse(url=target_url, status_code=status.HTTP_302_FOUND)


@router.get("/callback")
async def callback(
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> RedirectResponse:
    """Handle Google OAuth callback, exchange token, upsert user, and create session.

    Every failure redirects to the frontend's login error page with a fixed reason
    code, so users never land on a raw JSON error and provider text is never echoed.
    """
    if error:
        return login_error_redirect("denied" if error == "access_denied" else "provider_error")

    if not code or not state:
        return login_error_redirect("invalid_request")

    # Validate and consume one-time state token
    redirect_path = await validate_and_consume_oauth_state(redis, state)
    if not redirect_path:
        return login_error_redirect("invalid_state")

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            token_res = await client.post(
                GOOGLE_ACCESS_TOKEN_URL,
                headers={"Accept": "application/json"},
                data={
                    "client_id": get_google_client_id(),
                    "client_secret": get_google_client_secret(),
                    "code": code,
                    "redirect_uri": get_google_callback_url(),
                    "grant_type": "authorization_code",
                },
            )
            if token_res.status_code != 200:
                return login_error_redirect("provider_error")
            access_token = token_res.json().get("access_token")
            if not access_token:
                return login_error_redirect("provider_error")

            user_res = await client.get(
                GOOGLE_USER_API_URL,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/json",
                },
            )
            if user_res.status_code != 200:
                return login_error_redirect("provider_error")
            user_data = user_res.json()
    except httpx.HTTPError:
        return login_error_redirect("provider_error")

    google_id = user_data.get("sub")
    if not google_id:
        return login_error_redirect("provider_error")

    result = await db.execute(
        select(User).where(
            User.oauth_provider == "google",
            User.oauth_subject == str(google_id),
        )
    )
    user = result.scalar_one_or_none()

    if user is None:
        username = await allocate_username(db, username_base_from_name(user_data.get("name")))
        user = User(oauth_provider="google", oauth_subject=str(google_id), username=username)
        db.add(user)
        await db.commit()
        await db.refresh(user)
    # Existing users keep their handle: renaming on every login would break the
    # identity other readers know them by.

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
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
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
