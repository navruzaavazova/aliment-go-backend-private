.PHONY: install env gen lint fmt typecheck test check db up down migrate purge

ENV_FILE ?= .env  # окружение для запуска с хоста: make migrate ENV_FILE=…

install:  ## зависимости по uv.lock
	uv sync --locked

env:  ## локальный .env со случайными ключами (существующий не трогает)
	uv run python tools/make_env.py

gen:  ## модели из spec/ (D87); CI падает на диффе
	uv run python tools/gen_models.py

lint:
	uv run ruff check .
	uv run ruff format --check .

fmt:
	uv run ruff check --fix .
	uv run ruff format .

typecheck:
	uv run mypy

test:  ## нужен PostgreSQL: make db
	uv run pytest

check: lint typecheck test

db:  ## только PostgreSQL для тестов и локального запуска
	docker compose up -d --wait db

up:  ## локальное окружение: PostgreSQL, миграции, сервер на :8000
	docker compose up -d --build --wait

down:
	docker compose down

migrate:  ## миграции на DATABASE_URL из $(ENV_FILE) (локальная БД: make db)
	uv run --env-file $(ENV_FILE) alembic upgrade head

purge:  ## очистка по срокам: ключи, коды, ссылки, сессии, лимиты; уничтожение дел и аккаунтов (окружение из $(ENV_FILE))
	uv run --env-file $(ENV_FILE) python -m alimentgo.jobs.purge_expired
