# Pitchwire developer commands. CI runs: make install lint typecheck test build
PYTHON ?= python

.PHONY: install lint typecheck test build migrate dev cost

install:
	$(PYTHON) -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
	npm ci --prefix frontend

lint:
	cd backend && ruff check . && ruff format --check .
	npm --prefix frontend run lint

typecheck:
	cd backend && mypy .
	npm --prefix frontend run typecheck

test:
	cd backend && $(PYTHON) -m pytest
	npm --prefix frontend test

build:
	npm --prefix frontend run build

migrate:
	cd backend && alembic -c alembic/alembic.ini upgrade head

dev:
	trap 'kill 0' EXIT; \
	(cd backend && uvicorn main:app --reload --port 8000) & \
	npm --prefix frontend run dev

cost:
	cd backend && $(PYTHON) -m cli.cost
