.PHONY: lint format test test-unit test-integration up down migrate ingest help

# Default target
help:
	@echo "Available targets:"
	@echo "  lint             - Run ruff check and mypy --strict on all packages and services"
	@echo "  format           - Run ruff format on all packages and services"
	@echo "  test             - Run pytest on all packages and services"
	@echo "  test-unit        - Run unit tests (excluding integration tests)"
	@echo "  test-integration - Run integration tests (requires 'make up' first)"
	@echo "  up               - Start docker-compose services (Postgres, Redis, LocalStack)"
	@echo "  down             - Stop docker-compose services"
	@echo "  migrate          - Run database migrations"
	@echo "  ingest           - Run arXiv ingestion service locally (requires 'make up')"

# Packages and services to check
COMPONENTS := packages/shared-python services/ingestion services/api services/processing

lint:
	@for comp in $(COMPONENTS); do \
		echo "=== Linting $$comp ==="; \
		cd $$comp && uv run ruff check src/ && uv run mypy --strict src/; \
		cd - > /dev/null; \
	done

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
	cd services/api && uv run pytest tests/test_integration.py -v -m integration
	@echo "=== All integration tests passed ==="

up:
	docker compose up -d
	@echo "Waiting for services to be healthy..."
	@until docker compose ps | grep -E "(postgres|redis|localstack)" | grep -q "healthy"; do sleep 2; done
	@echo "All services healthy!"

down:
	docker compose down

migrate:
	cd services/api && uv run alembic upgrade head

ingest: up
	@echo "=== Running arXiv ingestion service ==="
	cd services/ingestion && \
	AWS_ENDPOINT_URL=http://localhost:4566 \
	AWS_ACCESS_KEY_ID=test \
	AWS_SECRET_ACCESS_KEY=test \
	AWS_DEFAULT_REGION=us-east-1 \
	uv run python -m infall_ingestion.main
