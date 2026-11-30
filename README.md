# qtrade-engine

Local quantitative research and supervised trading operations. Strategies run in Python. Research datasets and experiments stay local. The operations panel runs in a separate Compose project and can be linked from an external portal.

The first research iteration provides an hourly OHLC backtest from the CLI, with explicit costs and a reproducible JSON report. The research API and web are available locally. The [iteration plan](docs/product/research-iteration.md) defines their next integration milestone.

## Local start

Use Python 3.12, uv, Node 22, npm and Docker Compose.

```sh
make doctor
make setup
make research-backtest
make dev-up
```

The research web listens at `http://127.0.0.1:3000` and the API health endpoint at `http://127.0.0.1:8000/api/v1/health`. Configure ports in `.env` using `.env.example`.

| Command | Purpose |
| --- | --- |
| `make dev-down` | Stop the research services |
| `make reference` | Emit the original synthetic replay |
| `make research-backtest` | Backtest the hourly fixture and emit JSON |
| `make docs-check` | Validate documentation references and change routes |
| `make docs-suggest` | Find the checks relevant to a change |
| `make compose-check` | Verify research and operations network boundaries |
| `make quick-check` | Run the fast checks |
| `make ci` | Run the local validation suite |
| `make ops-config` | Validate an explicit operations image and network |

## Repository map

| Path | Responsibility |
| --- | --- |
| `apps/research-api`, `apps/research-web` | Local research services |
| `packages/engine` | Strategy, replay and accounting |
| `packages/adapters` | Provider contracts and historical data loaders |
| `packages/research` | Backtest use case, reports and CLI |
| `apps/ops-web` | Paper dashboard and same-origin operations gateway |
| `apps/ops-api`, `apps/runner` | Authorized commands, audit and simulated execution |
| `tests/fixtures` | Synthetic reference cases |
| `infra/compose` | Isolated research and operations projects |

## Documentation

- [Product plan](docs/product/project-plan.md) and [feasibility review](docs/product/feasibility-review.md).
- [Architecture](docs/architecture/qtrade-engine.md), [repository structure](docs/architecture/repository-structure.md) and [decisions](docs/adr/).
- [Local development](docs/runbooks/local-development.md), [testing](docs/runbooks/testing.md) and [deployment](docs/runbooks/docker-deployment.md).
- [Security](SECURITY.md), [agent rules](AGENTS.md) and [agent workflow](docs/runbooks/agent-development.md).

## License

The repository is published without an additional license.
