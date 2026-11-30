SHELL := /bin/sh
PYTHON ?= python3

RESEARCH_ENV = $(if $(wildcard .env),.env,.env.example)
RESEARCH = docker compose --env-file $(RESEARCH_ENV) -f infra/compose/compose.research.yaml
OPS = docker compose --project-name "$(or $(QTRADE_OPS_PROJECT),qtrade-ops)" -f infra/compose/compose.ops.yaml
PY_API = PYTHONPATH=$(RESEARCH_PYTHONPATH) uv run --directory apps/research-api --locked --extra dev
WEB = npm --prefix apps/research-web
RESEARCH_PYTHONPATH = $(CURDIR)/packages/engine:$(CURDIR)/packages/adapters:$(CURDIR)/packages/research
OPS_PYTHONPATH = $(RESEARCH_PYTHONPATH):$(CURDIR)/apps/runner:$(CURDIR)/apps/ops-api
VALIDATION_IMAGE = example.invalid/qtrade/ops-web@sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef

.PHONY: help doctor setup hooks-install hooks-run docs-check docs-suggest quick-check \
	dev-up dev-down dev-logs dev-ps compose-research-check compose-check ops-config ops-up ops-down ops-logs ops-stage-check ops-stage-live-check \
	lint format typecheck test ci api-lint api-format api-typecheck api-test api-migrate \
	web-lint web-format web-typecheck web-test engine-test reference research-backtest research-worker research-backfill ops-test ops-lint ops-typecheck

help:
	@echo "qtrade-engine"
	@echo "  make setup          Install local research dependencies and Git hooks"
	@echo "  make dev-up         Start the loopback-only research stack"
	@echo "  make reference      Run the synthetic replay and emit JSON"
	@echo "  make research-backtest  Run the hourly research fixture and emit JSON"
	@echo "  make ops-config     Validate an explicit operations image and network"
	@echo "  make ops-stage-check  Verify disposable paper staging in Docker"
	@echo "  make docs-check     Verify docs and change routing"
	@echo "  make ci             Run all local checks"

doctor:
	@command -v uv >/dev/null
	@command -v npm >/dev/null
	@$(PYTHON) --version
	@docker compose version

setup: doctor
	@uv sync --directory apps/research-api --locked --extra dev
	@$(WEB) ci
	@$(MAKE) hooks-install

hooks-install:
	@uv tool run --from pre-commit pre-commit install

hooks-run:
	@uv tool run --from pre-commit pre-commit run --all-files

docs-check:
	@$(PYTHON) scripts/docs_check.py
	@$(PYTHON) -m unittest discover -s scripts -p test_docs_guardrails.py

docs-suggest:
	@$(PYTHON) scripts/docs_suggest.py $(FILES)

quick-check: docs-check engine-test api-lint web-lint web-typecheck

dev-up: compose-research-check
	@$(RESEARCH) up --build -d --wait

dev-down:
	@$(RESEARCH) down

dev-logs:
	@$(RESEARCH) logs -f

dev-ps:
	@$(RESEARCH) ps

compose-research-check:
	@$(RESEARCH) config --format json | $(PYTHON) scripts/check_compose.py research

compose-check: compose-research-check
	@QTRADE_OPS_WEB_IMAGE=$(VALIDATION_IMAGE) QTRADE_OPS_PY_IMAGE=$(VALIDATION_IMAGE) \
		QTRADE_INGRESS_NETWORK=qtrade-validation QTRADE_OPS_AUTH_FILE=/tmp/qtrade-validation-auth \
		QTRADE_PAPER_CONFIG_FILE=/tmp/qtrade-validation-config \
		$(OPS) config --format json | $(PYTHON) scripts/check_compose.py ops

ops-config:
	@$(OPS) config --format json | $(PYTHON) scripts/check_compose.py ops

ops-up: ops-config
	@$(OPS) up -d --wait --no-build --pull always

ops-down: ops-config
	@$(OPS) down

ops-logs: ops-config
	@$(OPS) logs -f

ops-stage-check:
	@$(PYTHON) tests/staging/paper.py

ops-stage-live-check:
	@$(PYTHON) tests/staging/paper.py --live

lint: api-lint web-lint ops-lint

format: api-format web-format

typecheck: api-typecheck web-typecheck ops-typecheck

test: engine-test api-test web-test ops-test

ci: docs-check compose-check lint typecheck test

api-lint:
	@$(PY_API) ruff check src tests alembic/versions ../../packages ../../tests

api-format:
	@$(PY_API) ruff format src tests alembic/versions ../../packages ../../tests

api-typecheck:
	@$(PY_API) mypy src ../../packages

api-test:
	@$(PY_API) pytest

api-migrate:
	@$(PY_API) alembic upgrade head

web-lint:
	@$(WEB) run lint

web-format:
	@$(WEB) run format

web-typecheck:
	@$(WEB) run typecheck

web-test:
	@$(WEB) test -- --runInBand

research-backfill:
	@$(PY_API) python -m app.modules.datasets.backfill

research-worker:
	@$(PY_API) python -m app.modules.runs.worker

ops-lint:
	@$(PY_API) ruff check ../../apps/runner/qtrade_runner ../../apps/ops-api/qtrade_ops ../../tests/ops

ops-typecheck:
	@$(PY_API) mypy ../../apps/runner/qtrade_runner ../../apps/ops-api/qtrade_ops ../../packages

ops-test:
	@PYTHONPATH=$(OPS_PYTHONPATH) $(PYTHON) -m unittest discover -s tests/ops

engine-test:
	@PYTHONPATH=$(RESEARCH_PYTHONPATH) $(PYTHON) -m unittest discover -s tests

reference:
	@PYTHONPATH=packages/engine $(PYTHON) -m qtrade_engine tests/fixtures/next-bar-replay.json

research-backtest:
	@PYTHONPATH=$(RESEARCH_PYTHONPATH) $(PYTHON) -m qtrade_research \
		--instrument BTC/EUR --source-format kraken-ohlcvt \
		--data tests/fixtures/hourly-backtest.csv --config tests/fixtures/hourly-backtest-config.json
