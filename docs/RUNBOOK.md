# Runbook

## Prerequisites

- Python ≥ 3.12
- [uv](https://docs.astral.sh/uv/) for Python dependency management
- Docker and Docker Compose
- Node.js ≥ 18 and npm (for the web frontend, Phase 1+)

## First-time setup

```bash
# Clone and enter the repo
cd InFall

# Install all Python dependencies (uv workspace)
uv sync --all-packages

# Start infrastructure (Postgres, Redis, LocalStack)
make up

# Run database migrations
make migrate
```

## Running services

```bash
# Start infrastructure
make up

# Run ingestion (fetches papers from arXiv, stores in DB, publishes events)
make ingest

# Start the API server (once endpoints exist)
# make api

# Start the web dev server (once frontend exists)
# make dev-web

# Start everything for local development
# make dev
```

## Testing

```bash
# Unit tests only (no Docker required)
make test-unit

# Integration tests (requires 'make up' + 'make migrate' first)
make test-integration

# Lint (ruff + mypy --strict)
make lint

# Format code
make format
```

## Database

- URL: `postgresql+asyncpg://infall:infall@localhost:5432/infall`
- Managed by Alembic. Migrations live in `services/api/alembic/versions/`.
- Run migrations: `make migrate`
- Create a new migration: `cd services/api && uv run alembic revision --autogenerate -m "description"`

## Infrastructure

Docker Compose provides:
- **Postgres** (pgvector/pgvector:pg16) on port 5432
- **Redis** (redis:7-alpine) on port 6379
- **LocalStack** (localstack:3.5, SNS+SQS) on port 4566

```bash
make up      # start
make down    # stop
```

## Troubleshooting

- **Integration tests fail**: Ensure Docker services are running (`make up`) and migrations applied (`make migrate`).
- **`uv` not found**: Install via `curl -LsSf https://astral.sh/uv/install.sh | sh`.
- **Port conflicts**: Check for processes on 5432, 6379, 4566.
