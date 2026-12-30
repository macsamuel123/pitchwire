# Pitchwire developer commands. CI runs: make install lint typecheck test build e2e
PYTHON ?= python

.PHONY: install lint typecheck test build e2e migrate dev cost eval eval-guard optimize config-check seed demo export-config

install:
	$(PYTHON) -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
	npm ci --prefix frontend
	cd frontend && npx playwright install chromium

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
	cd frontend && BUILD_LEAK_TEST=1 npx vitest run lib/build-leak.test.ts

e2e:
	cd frontend && E2E_TARGET=mock PYTHON=$(PYTHON) npx playwright test --project=mock
	cd frontend && E2E_TARGET=live PYTHON=$(PYTHON) npx playwright test --project=live

migrate:
	cd backend && alembic -c alembic/alembic.ini upgrade head

dev:
	trap 'kill 0' EXIT; \
	(cd backend && uvicorn main:app --reload --port 8000) & \
	npm --prefix frontend run dev

cost:
	cd backend && $(PYTHON) -m cli.cost

# Compare models and scoring prompts on the config's labelled leads (M18). Spends real money
# unless FAKE_PROVIDERS=true. MODELS=a,b VARIANTS=default,strict LIMIT=N
eval:
	cd backend && $(PYTHON) -m cli.eval $(if $(MODELS),--models $(MODELS)) \
		$(if $(VARIANTS),--prompt-variant $(VARIANTS)) $(if $(LIMIT),--limit $(LIMIT))

# The security screen's catch rate and false alarms on a labelled set (M55). CASES=file.jsonl
eval-guard:
	cd backend && $(PYTHON) -m cli.guard_eval $(CASES)

# Export human-approved drafts as few-shot / distillation examples (PII masked).
# SOURCE=pitch|outreach|both OUT=path LIMIT=N WORKSPACE=id REJECTED=1
fewshots:
	cd backend && $(PYTHON) -m cli.fewshots $(if $(SOURCE),--source $(SOURCE)) \
		$(if $(OUT),--out $(OUT)) $(if $(LIMIT),--limit $(LIMIT)) \
		$(if $(WORKSPACE),--workspace $(WORKSPACE)) $(if $(REJECTED),--include-rejected)

# Auto-tune the scoring prompt against the labelled leads; writes the winner for review.
# Spends real money unless FAKE_PROVIDERS=true. COUNT=N MODELS=a,b LIMIT=N OUT=path
optimize:
	cd backend && $(PYTHON) -m cli.optimize $(if $(COUNT),--count $(COUNT)) \
		$(if $(MODELS),--models $(MODELS)) $(if $(LIMIT),--limit $(LIMIT)) \
		$(if $(OUT),--out $(OUT))

# Config files with the dashboard's saved settings applied (M33). OUT=folder
export-config:
	cd backend && $(PYTHON) -m cli.settings export --out $(or $(OUT),../config.export)

config-check:
	cd backend && CONSULTANCY_CONFIG=$${CONSULTANCY_CONFIG:-config.demo} $(PYTHON) -m consultancy.check

seed:
	cd backend && $(PYTHON) -m consultancy.seed

# The real app with fictional demo data and fake providers, in one command (M31).
demo:
	$(PYTHON) scripts/demo.py
