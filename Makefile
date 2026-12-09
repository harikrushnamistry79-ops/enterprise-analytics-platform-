.PHONY: help up down logs ps migrate seed dev-api test

COMPOSE = docker compose -f infrastructure/compose/docker-compose.yml --env-file .env

help:
	@echo "Available commands:"
	@echo "  make up        - Start PostgreSQL, MongoDB, Redis, MinIO, Mailpit"
	@echo "  make down      - Stop core containers"
	@echo "  make ps        - Check container health status"
	@echo "  make logs      - Tail container logs"
	@echo "  make migrate   - Run Alembic migrations (alembic upgrade head)"
	@echo "  make seed      - Seed plans, roles, permissions, and demo tenant"
	@echo "  make dev-api   - Start FastAPI dev server with reload"
	@echo "  make test      - Run pytest suite"

up:
	$(COMPOSE) up -d

down:
	$(COMPOSE) down

ps:
	$(COMPOSE) ps

logs:
	$(COMPOSE) logs -f

migrate:
	cd backend && alembic upgrade head

seed:
	cd backend && python -m app.db.seed --with-demo

dev-api:
	cd backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

test:
	pytest tests
