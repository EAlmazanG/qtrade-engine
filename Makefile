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

SCOPE ?= all
PAPER ?= 0
LIVE ?= 0

.PHONY: help setup up down logs status demo benchmark benchmark-charts benchmark-parallel ci lint typecheck format test \
	docs-check docs-suggest compose-check stage ops-config ops-up ops-down ops-logs migrate worker backfill

help:
	@printf '%s\n' \
	  'make up            Start the local workspace' \
	  'make up PAPER=1    Also start paper bots and provision their local token on first use' \
	  'make status        List local services' \
	  'make logs          Follow local service logs' \
	  'make down          Stop local services' \
	  'make setup         Install locked dependencies and Git hooks' \
	  'make demo          Run the hourly backtest fixture' \
	  'make benchmark-charts  Measure verified chart reads and zoom' \
	  'make benchmark-parallel  Compare serial and parallel fold reports' \
	  'make benchmark     Measure synthetic replay and reporting' \
	  'make ci            Run all repository checks' \
	  'make stage         Verify disposable Docker staging' \
	  'make test          Run tests (SCOPE=core, api or web to focus)' \
	  'make lint, typecheck or format (SCOPE=python or web to focus)'

setup:
	@uv sync --directory apps/research-api --locked --extra dev
	@$(WEB) ci
	@uv tool run --from pre-commit pre-commit install

up:
	@$(if $(filter 0 1,$(PAPER)),:,$(error PAPER must be 0 or 1))
	@$(RESEARCH) --profile paper config --format json | $(PYTHON) scripts/check_compose.py research
ifeq ($(PAPER),1)
	@$(RESEARCH) --profile paper config --format json | $(PYTHON) scripts/create_local_paper_auth.py
	@$(RESEARCH) --profile paper up --build -d --wait
else
	@$(RESEARCH) up --build -d --wait
endif

down:
	@$(RESEARCH) --profile paper down

logs:
	@$(RESEARCH) --profile paper logs -f

status:
	@$(RESEARCH) --profile paper ps

docs-check:
	@$(PYTHON) scripts/docs_check.py
	@$(PYTHON) -m unittest discover -s scripts -p 'test_*.py'

docs-suggest:
	@$(PYTHON) scripts/docs_suggest.py $(FILES)

compose-check:
	@$(RESEARCH) --profile paper config --format json | $(PYTHON) scripts/check_compose.py research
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

stage:
	@$(if $(filter 0 1,$(LIVE)),:,$(error LIVE must be 0 or 1))
	@$(PYTHON) tests/staging/paper.py $(if $(filter 1,$(LIVE)),--live)

ci: docs-check compose-check
	@$(MAKE) lint typecheck test SCOPE=all

lint typecheck format:
	@$(if $(filter all python web,$(SCOPE)),:,$(error SCOPE must be all, python or web))
ifneq ($(filter all python,$(SCOPE)),)
	@$(PY_API) $(python_$@)
endif
ifneq ($(filter all web,$(SCOPE)),)
	@$(WEB) run $@
endif

python_paths = src tests alembic/versions ../../packages ../../tests ../../apps/runner/qtrade_runner ../../apps/ops-api/qtrade_ops
python_lint = ruff check $(python_paths)
python_typecheck = mypy src ../../packages ../../apps/runner/qtrade_runner ../../apps/ops-api/qtrade_ops
python_format = ruff format $(python_paths)

test:
	@$(if $(filter all core api web,$(SCOPE)),:,$(error SCOPE must be all, core, api or web))
ifneq ($(filter all core,$(SCOPE)),)
	@PYTHONPATH=$(RESEARCH_PYTHONPATH) $(PYTHON) -m unittest discover -s tests
	@PYTHONPATH=$(OPS_PYTHONPATH) $(PYTHON) -m unittest discover -s tests/ops
endif
ifneq ($(filter all api,$(SCOPE)),)
	@$(PY_API) pytest
endif
ifneq ($(filter all web,$(SCOPE)),)
	@$(WEB) test -- --runInBand
endif

benchmark-charts:
	@$(PY_API) python ../../scripts/benchmark_charts.py $(BENCH_ARGS)

benchmark-parallel:
	@PYTHONPATH=$(RESEARCH_PYTHONPATH) $(PYTHON) scripts/benchmark_parallel.py

benchmark:
	@PYTHONPATH=$(RESEARCH_PYTHONPATH) $(PYTHON) scripts/benchmark_research.py $(BENCH_ARGS)

demo:
	@PYTHONPATH=$(RESEARCH_PYTHONPATH) $(PYTHON) -m qtrade_research \
		--instrument BTC/EUR --source-format kraken-ohlcvt \
		--data tests/fixtures/hourly-backtest.csv --config tests/fixtures/hourly-backtest-config.json

migrate:
	@$(PY_API) alembic upgrade head

worker:
	@$(PY_API) python -m app.modules.runs.worker

backfill:
	@$(PY_API) python -m app.modules.datasets.backfill
