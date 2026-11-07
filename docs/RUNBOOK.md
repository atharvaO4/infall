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

- **Integration tests fail**: Ensure Docker services are running (`make up`) and migrations applied (`make migrate`).
- **`uv` not found**: Install via `curl -LsSf https://astral.sh/uv/install.sh | sh`.
- **Port conflicts**: Check for processes on 5432, 6379, 4566, 8000, 3000.
