"""Main FastAPI application for InFall API."""

import os
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from infall_api.auth import AuthenticatedUser, get_current_user
from infall_api.routes import auth, comments, papers, summarize, votes
from infall_api.schemas import CurrentUserResponse

app = FastAPI(title="InFall API")

# Configure CORS allowlist from environment
raw_cors = os.environ.get("CORS_ORIGINS", "http://localhost:3000")
cors_origins = [origin.strip() for origin in raw_cors.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register route modules
app.include_router(papers.router)
app.include_router(auth.router)
app.include_router(votes.router)
app.include_router(comments.router)
app.include_router(summarize.router)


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
