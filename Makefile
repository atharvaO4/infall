.PHONY: lint format test test-unit test-integration up down migrate ingest featured worker dev dev-api dev-web build-web help

# Default target
help:
	@echo "Available targets:"
	@echo "  lint             - Run ruff check and mypy --strict on Python; eslint and tsc on web"
	@echo "  format           - Run ruff format on all packages and services"
	@echo "  test             - Run pytest on all packages and services"
	@echo "  test-unit        - Run unit tests (excluding integration tests)"
	@echo "  test-integration - Run integration tests (requires 'make up' first)"
	@echo "  build-web        - Run Next.js production build"
	@echo "  up               - Start docker-compose services (Postgres, Redis, LocalStack)"
	@echo "  down             - Stop docker-compose services"
	@echo "  migrate          - Run database migrations"
	@echo "  ingest           - Run arXiv ingestion service locally (requires 'make up')"
	@echo "  featured         - Run featured papers job to queue top unsummarized papers"
	@echo "  worker           - Run processing worker to consume summarization queue"
	@echo "  dev-api          - Run FastAPI backend service on http://localhost:8000"
	@echo "  dev-web          - Run Next.js web frontend on http://localhost:3000"
	@echo "  dev              - Start docker services, API, and Web frontend concurrently"

# Packages and services to check
COMPONENTS := packages/shared-python services/ingestion services/api services/processing

# Load the root .env (when present) into API processes started from services/api.
API_ENV_FILE := $(if $(wildcard .env),--env-file ../../.env,)

lint:
	@for comp in $(COMPONENTS); do \
		echo "=== Linting $$comp ==="; \
		cd $$comp && uv run ruff check src/ && uv run mypy --strict src/; \
		cd - > /dev/null; \
	done
	@echo "=== Linting web ==="
	cd web && npm run lint && npm run typecheck

format:
	@for comp in $(COMPONENTS); do \
		echo "=== Formatting $$comp ==="; \
		cd $$comp && uv run ruff format src/ tests/; \
		cd - > /dev/null; \
	done

test:
	@for comp in $(COMPONENTS); do \
		echo "=== Testing $$comp ==="; \
		cd $$comp && uv run pytest -v; \
		cd - > /dev/null; \
	done

test-unit:
	@for comp in $(COMPONENTS); do \
		echo "=== Unit testing $$comp ==="; \
		cd $$comp && uv run pytest -v -m "not integration"; \
		cd - > /dev/null; \
	done

# Integration tests require running services (make up)
test-integration: up
	@echo "=== Running integration tests ==="
	@echo "--- Ingestion DB integration tests ---"
	cd services/ingestion && AWS_ENDPOINT_URL=http://localhost:4566 uv run pytest tests/test_integration.py -v -m integration
	@echo "--- Event bus smoke test (publish -> consume) ---"
	cd services/processing && AWS_ENDPOINT_URL=http://localhost:4566 uv run pytest tests/test_integration.py -v -m integration
	@echo "--- API DB integration tests ---"
	cd services/api && AWS_ENDPOINT_URL=http://localhost:4566 uv run pytest tests/test_integration.py -v -m integration
	@echo "=== All integration tests passed ==="

build-web:
	@echo "=== Building web frontend ==="
	cd web && npm run build

up:
	docker compose up -d
	@echo "Waiting for services to be healthy..."
	@until docker compose ps | grep -E "(postgres|redis|localstack)" | grep -q "healthy"; do sleep 2; done
	@echo "All services healthy!"

down:
	docker compose down

migrate:
	cd services/api && uv run $(API_ENV_FILE) alembic upgrade head

ingest: up
	@echo "=== Running arXiv ingestion service ==="
	cd services/ingestion && \
	AWS_ENDPOINT_URL=http://localhost:4566 \
	AWS_ACCESS_KEY_ID=test \
	AWS_SECRET_ACCESS_KEY=test \
	AWS_DEFAULT_REGION=us-east-1 \
	uv run python -m infall_ingestion.main

featured: up
	@echo "=== Running featured papers job ==="
	cd services/processing && \
	AWS_ENDPOINT_URL=http://localhost:4566 \
	AWS_ACCESS_KEY_ID=test \
	AWS_SECRET_ACCESS_KEY=test \
	AWS_DEFAULT_REGION=us-east-1 \
	uv run python -m infall_processing.featured $(ARGS)

worker: up
	@echo "=== Running paper processing worker ==="
	cd services/processing && \
	AWS_ENDPOINT_URL=http://localhost:4566 \
	AWS_ACCESS_KEY_ID=test \
	AWS_SECRET_ACCESS_KEY=test \
	AWS_DEFAULT_REGION=us-east-1 \
	uv run python -m infall_processing.main

dev-api: up
	@echo "=== Starting API server on http://localhost:8000 ==="
	cd services/api && uv run $(API_ENV_FILE) uvicorn infall_api.main:app --reload --port 8000

dev-web:
	@echo "=== Starting Web frontend on http://localhost:3000 ==="
	cd web && npm run dev

dev: up
	@echo "=== Starting InFall development environment ==="
	@echo "API: http://localhost:8000 | Web: http://localhost:3000"
	@trap 'kill 0' EXIT; \
	(cd services/api && uv run $(API_ENV_FILE) uvicorn infall_api.main:app --reload --port 8000) & \
	(cd web && npm run dev) & \
	wait
