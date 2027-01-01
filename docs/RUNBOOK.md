# Runbook

## Prerequisites

- Python ≥ 3.12
- [uv](https://docs.astral.sh/uv/) for Python dependency management
- Docker and Docker Compose
- Node.js ≥ 20 and npm (for the web frontend)

## First-time setup

```bash
# Clone and enter the repo
cd InFall

# Install all Python dependencies (uv workspace)
uv sync --all-packages

# Install Web frontend dependencies
cd web && npm ci && cd ..

# Copy environment example
cp .env.example .env

# Start infrastructure (Postgres, Redis, LocalStack)
make up

# Run database migrations
make migrate

# Seed papers from arXiv
make ingest
```

## Running services

```bash
# Start full local development environment (Docker + API on :8000 + Web on :3000)
make dev

# Or start services individually:
make up       # Postgres, Redis, LocalStack
make dev-api  # FastAPI backend service on http://localhost:8000
make dev-web  # Next.js web frontend on http://localhost:3000

# Run ingestion (fetches papers from arXiv, stores in DB, publishes events)
make ingest

# Run featured papers job (marks newest unsummarized papers as featured and queues for summarization)
make featured

# Run paper processing worker (consumes summarize.requested queue, generates LLM summaries, updates DB)
make worker
```

## Testing & Quality Gates

```bash
# Full lint (ruff + mypy --strict for Python; eslint + strict tsc for Web)
make lint

# Unit tests only (no Docker or network required)
make test-unit

# Integration tests (requires 'make up' + 'make migrate' first)
make test-integration

# Production build of Web frontend
make build-web

# Format Python code
make format
```

## Google sign-in configuration

Sign-in uses Google OAuth (ADR 0006). Without credentials the site still works read-only and
"Log in with Google" lands on a "Sign-in is not set up" page.

1. In [Google Cloud Console](https://console.cloud.google.com/apis/credentials), create (or pick)
   a project and configure the OAuth consent screen (External, app name `InFall (Local)`,
   scopes `openid`, `email`, `profile`; add yourself as a test user while in testing mode).
2. Create credentials → **OAuth client ID** → type **Web application**.
   - Authorized redirect URI: `http://localhost:8000/auth/callback`
3. In `.env`:
   ```bash
   GOOGLE_CLIENT_ID=...
   GOOGLE_CLIENT_SECRET=...
   GOOGLE_CALLBACK_URL=http://localhost:8000/auth/callback
   ```
4. Restart the API (`make dev-api` or `make dev`). The API targets load the root `.env`
   automatically through `uv run --env-file`.

### Production settings
- `FRONTEND_URL` — the site origin the API redirects to after sign-in.
- `CORS_ORIGINS` — comma-separated origins allowed to call the API with cookies.
- `COOKIE_SECURE=true` — required behind HTTPS.
- `GOOGLE_CALLBACK_URL` — must match the redirect URI registered with Google exactly.
- `API_INTERNAL_URL` — optional; the API address the Next.js server uses if it differs from
  `NEXT_PUBLIC_API_URL`.

## LLM budget

- `LLM_DAILY_CAP` (default 200) limits LLM calls per UTC day across all workers.
- Check today's usage:
  ```bash
  docker exec infall-postgres psql -U infall -d infall -c "select * from llm_usage order by day desc limit 7;"
  ```
- When the cap is reached, new summaries are marked `failed` and readers can retry the next day.

## Database

- URL: `postgresql+asyncpg://infall:infall@localhost:5432/infall`
- Managed by Alembic. Migrations live in `services/api/alembic/versions/`.
- Run migrations: `make migrate`
- Create a new migration: `cd services/api && uv run alembic revision -m "description"`

## Infrastructure

Docker Compose provides:
- **Postgres** (`pgvector/pgvector:pg16`) on port 5432
- **Redis** (`redis:7-alpine`) on port 6379
- **LocalStack** (`localstack/localstack:3.5`, SNS+SQS) on port 4566

```bash
make up      # start
make down    # stop
```

## Troubleshooting

- **Integration tests fail**: Ensure Docker services are running (`make up`) and migrations applied (`make migrate`). Integration tests create their own paper and users and delete them afterwards; they do not need ingested data.
- **Sign-in goes to "Sign-in is not set up"**: `GOOGLE_CLIENT_ID` is empty in `.env`, or the API was started without the `make` targets that load `.env`.
- **Summaries stay "Writing a summary…"**: the worker is not running (`make worker`). After 15 minutes a stuck claim can be re-requested.
- **A summary request returns 503**: the event bus (LocalStack) is down; start it with `make up`. The paper is marked `failed`, so it can be retried.
- **`uv` not found**: Install via `curl -LsSf https://astral.sh/uv/install.sh | sh`.
- **Port conflicts**: Check for processes on 5432, 6379, 4566, 8000, 3000.
- **`make build-web` fails fetching a font**: the build downloads Plus Jakarta Sans from Google Fonts once (ADR 0009) and needs network access. `make dev-web` offline falls back to the system font.
