"""Main FastAPI application for InFall API."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from infall_api.auth import CSRF_HEADER_NAME, AuthenticatedUser, get_current_user
from infall_api.database import engine
from infall_api.redis_client import close_redis
from infall_api.routes import (
    annotations,
    assistant,
    auth,
    comments,
    papers,
    reader,
    reading,
    summarize,
    votes,
)
from infall_api.schemas import CurrentUserResponse


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Release pooled connections cleanly on shutdown."""
    yield
    await close_redis()
    await engine.dispose()


app = FastAPI(title="InFall API", lifespan=lifespan)

# Configure CORS allowlist from environment
raw_cors = os.environ.get("CORS_ORIGINS", "http://localhost:3000")
cors_origins = [origin.strip() for origin in raw_cors.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", CSRF_HEADER_NAME],
)

# Register route modules
app.include_router(papers.router)
app.include_router(auth.router)
app.include_router(votes.router)
app.include_router(comments.router)
app.include_router(summarize.router)
app.include_router(reader.router)
app.include_router(annotations.router)
app.include_router(reading.router)
app.include_router(assistant.router)


@app.get("/me", response_model=CurrentUserResponse)
async def me(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> CurrentUserResponse:
    """Current user endpoint matching ADR 0004 specification."""
    return CurrentUserResponse(id=user.id, username=user.username, logged_in=True)


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok"}
