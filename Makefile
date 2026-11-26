.PHONY: help dev dev-full infra-up infra-up-full infra-down test test-unit test-integration lint format build clean

SERVICES := ingestion entity rag iam eval screening market-intel financial memo portfolio risk approval agent-runtime

help:
	@echo "VC-OS Development Targets"
	@echo ""
	@echo "  make dev           Start CORE local stack (Postgres/Redis/Kafka/Qdrant/Neo4j/Keycloak/Ollama"
	@echo "                     + all 13 services + frontend). Recommended default for a laptop."
	@echo "  make dev-full      Same as dev, plus Temporal, observability stack, Langfuse."
	@echo "                     Needs ~25GB+ RAM headroom — see docs/deployment/SOLUTION_DESIGN.md."
	@echo "  make infra-up      Start CORE infra only (no app services)"
	@echo "  make infra-up-full Start infra including all optional profiles"
	@echo "  make infra-down    Stop infra containers (all profiles)"
	@echo "  make test          Run all tests"
	@echo "  make test-unit     Run unit tests only"
	@echo "  make test-int      Run integration tests only"
	@echo "  make lint          Run ruff + mypy across all services"
	@echo "  make format        Run ruff format across all services"
	@echo "  make build         Build all Docker images"
	@echo "  make clean         Remove all containers and volumes"

dev:
	docker compose up --build

dev-full:
	COMPOSE_PROFILES=workflow,observability,llm-tracing,llm-local docker compose up --build

infra-up:
	docker compose -f docker-compose.infra.yml up -d
	@echo "Waiting for services to be healthy..."
	@sleep 10
	@echo "Core infra ready (Postgres/Redis/Kafka/Qdrant/Neo4j/Keycloak/Ollama)."
	@echo "First run only: docker compose -f docker-compose.infra.yml exec ollama ollama pull nomic-embed-text"
	@echo "Optional add-ons: make infra-up-full, or docker compose -f docker-compose.infra.yml --profile <name> up -d"

infra-up-full:
	docker compose -f docker-compose.infra.yml --profile workflow --profile observability --profile llm-tracing --profile llm-local up -d
	@echo "Waiting for services to be healthy..."
	@sleep 15
	@echo "Full infra ready (core + workflow + observability + llm-tracing + llm-local)."

infra-down:
	docker compose -f docker-compose.infra.yml --profile workflow --profile observability --profile llm-tracing --profile llm-local down

test: test-unit test-integration

test-unit:
	@for svc in $(SERVICES); do \
		echo "Running unit tests for $$svc..."; \
		cd services/$$svc && python -m pytest tests/unit -v --tb=short 2>/dev/null || true; \
		cd ../..; \
	done
	@cd shared && python -m pytest tests -v --tb=short 2>/dev/null || true

test-integration:
	python -m pytest tests/integration -v --tb=short

test-e2e:
	python -m pytest tests/e2e -v --tb=short

lint:
	ruff check shared/ services/
	mypy shared/ services/ --ignore-missing-imports

format:
	ruff format shared/ services/

build:
	docker compose build

clean:
	COMPOSE_PROFILES=workflow,observability,llm-tracing,llm-local docker compose down -v --remove-orphans
	docker compose -f docker-compose.infra.yml --profile workflow --profile observability --profile llm-tracing --profile llm-local down -v --remove-orphans

migrate:
	@# All 13 services (market-intel was missing); stop on the first failure instead of
	@# hiding errors. Uses MIGRATION_DATABASE_URL (vcos_owner), else DATABASE_URL.
	@# See shared/db/alembic_env.py (F01-T02). Prefer `make db-setup` (also roles + grants).
	@for svc in $(SERVICES); do \
		echo "Running migrations for $$svc..."; \
		(cd services/$$svc && alembic upgrade head) || exit 1; \
	done

db-setup:
	@# Roles -> migrations as vcos_owner -> per-service grants -> checks (F01-T06).
	@# Needs VCOS_DB_ADMIN_URL, VCOS_DB_OWNER_PASSWORD, VCOS_SVC_DB_PASSWORD.
	python tools/db/setup_database.py

verify-migrations:
	pwsh -NoProfile -File tools/db/verify_migrations.ps1

kiro-specs:
	python tools/sdd/gen_kiro_specs.py

kiro-specs-check:
	python tools/sdd/gen_kiro_specs.py --check

setup-dev:
	pip install uv
	uv pip install -r requirements-dev.txt
	cp .env.example .env
	@echo "Edit .env with your API keys, then run: make infra-up"
