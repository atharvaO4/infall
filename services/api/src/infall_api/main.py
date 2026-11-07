"""Main FastAPI application for InFall API."""

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from infall_api.routes import papers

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


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok"}
