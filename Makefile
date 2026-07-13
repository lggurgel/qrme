COMPOSE = docker compose

.PHONY: up down logs migrate makemigrations shell test lint format worker-logs flower clean

up: .env
	$(COMPOSE) up -d --build

.env:
	cp .env.example .env

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f

migrate:
	$(COMPOSE) run --rm web python manage.py migrate

makemigrations:
	$(COMPOSE) run --rm web python manage.py makemigrations

shell:
	$(COMPOSE) run --rm web python manage.py shell

test:
	$(COMPOSE) run --rm web pytest

lint:
	$(COMPOSE) run --rm web sh -c "ruff check . && ruff format --check ."

format:
	$(COMPOSE) run --rm web sh -c "ruff format . && ruff check --fix ."

worker-logs:
	$(COMPOSE) logs -f worker

flower:
	$(COMPOSE) --profile monitoring up -d flower
	@echo "Flower: http://localhost:5555"

clean:
	$(COMPOSE) down -v --remove-orphans
