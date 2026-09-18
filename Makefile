.PHONY: lint format test test-unit test-integration up down migrate help

# Default target
help:
	@echo "Available targets:"
	@echo "  lint           - Run ruff check and mypy --strict on all services"
	@echo "  format         - Run ruff format on all services"
	@echo "  test           - Run pytest on all services (unit tests)"
	@echo "  test-unit      - Run unit tests (alias for test)"
	@echo "  test-integration - Run integration tests (requires 'make up' first)"
	@echo "  up             - Start docker-compose services (Postgres, Redis, LocalStack)"
	@echo "  down           - Stop docker-compose services"
	@echo "  migrate        - Run database migrations"

# Services to check
SERVICES := services/ingestion services/api services/processing

lint:
	@for svc in $(SERVICES); do \
		echo "=== Linting $$svc ==="; \
		cd $$svc && uv run ruff check src/ && uv run mypy --strict src/; \
		cd - > /dev/null; \
	done

format:
	@for svc in $(SERVICES); do \
		echo "=== Formatting $$svc ==="; \
		cd $$svc && uv run ruff format src/ tests/; \
		cd - > /dev/null; \
	done

test:
	@for svc in $(SERVICES); do \
		echo "=== Testing $$svc ==="; \
		cd $$svc && uv run pytest -v; \
		cd - > /dev/null; \
	done

test-unit: test

# Integration tests require running services (make up)
test-integration: up
	@echo "=== Running integration tests ==="
	@echo "--- Ingestion DB integration tests ---"
	cd services/ingestion && AWS_ENDPOINT_URL=http://localhost:4566 uv run pytest tests/test_integration.py -v
	@echo "--- Event bus smoke test (publish -> consume) ---"
	cd services/processing && AWS_ENDPOINT_URL=http://localhost:4566 uv run pytest tests/test_integration.py -v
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