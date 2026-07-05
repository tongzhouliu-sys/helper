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
	@echo "check: workspace scaffold OK"
