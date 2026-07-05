COMPOSE := docker compose --env-file .env -f infra/compose/docker-compose.yml

.PHONY: up down ps logs check

up:
	@test -f .env || cp .env.example .env
	$(COMPOSE) up -d --wait

down:
	$(COMPOSE) down

ps:
	$(COMPOSE) ps

logs:
	$(COMPOSE) logs -f

check:
	uv sync --all-packages
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy apps/api/api apps/worker/worker packages/schemas/schemas packages/prompts/prompts infra/alembic infra/scripts
	uv run pytest
