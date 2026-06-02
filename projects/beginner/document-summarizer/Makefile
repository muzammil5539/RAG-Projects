# Document Summarizer — developer Makefile
# Targets are POSIX-compatible; on Windows run from Git Bash or WSL2.

.PHONY: help up down restart logs ps build \
        api-shell worker-shell db-shell \
        migrate migration revision lint format typecheck \
        test test-unit test-integration test-e2e \
        purge clean nuke

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ---------- Stack lifecycle ----------
up: ## Start the full docker stack (detached)
	docker compose up -d --build

down: ## Stop the stack
	docker compose down

restart: down up ## Restart the stack

logs: ## Tail logs for all services
	docker compose logs -f --tail=100

ps: ## Show running services
	docker compose ps

build: ## Rebuild images
	docker compose build

# ---------- Shells ----------
api-shell: ## Open a shell in the API container
	docker compose exec api bash

worker-shell: ## Open a shell in the worker container
	docker compose exec worker bash

db-shell: ## Open psql against the dev database
	docker compose exec postgres psql -U docsum -d docsum

# ---------- Migrations ----------
migrate: ## Run all pending Alembic migrations
	docker compose exec api alembic upgrade head

migration: ## Generate a new migration. Usage: make migration name="add_foo_table"
	docker compose exec api alembic revision --autogenerate -m "$(name)"

# ---------- Code quality ----------
lint: ## Run linters across api + web
	docker compose exec api ruff check .
	docker compose exec api mypy src
	cd apps/web && pnpm lint

format: ## Auto-format code
	docker compose exec api ruff format .
	cd apps/web && pnpm format

typecheck: ## Static type-check
	docker compose exec api mypy src
	cd apps/web && pnpm typecheck

# ---------- Tests ----------
test: test-unit test-integration ## Run all backend tests

test-unit: ## Backend unit tests
	docker compose exec api pytest tests/unit -v

test-integration: ## Backend integration tests
	docker compose exec api pytest tests/integration -v

test-e2e: ## Frontend Playwright e2e
	cd apps/web && pnpm exec playwright test

# ---------- Operations ----------
purge: ## Manually run the 12-week retention purge
	docker compose exec api python -m doc_summarizer.workers.tasks --purge-now

# ---------- Cleanup ----------
clean: ## Remove containers and dangling images
	docker compose down --remove-orphans
	docker image prune -f

nuke: ## DANGER: remove containers AND volumes (data loss)
	docker compose down -v --remove-orphans
