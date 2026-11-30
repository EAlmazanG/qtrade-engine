# qtrade-engine

Local quantitative research and supervised trading operations. Strategies run in Python. Research datasets and experiments stay local. The operations panel runs in a separate Compose project and can be linked from an external portal.

The first research iteration provides an hourly OHLC backtest from the CLI, with explicit costs and a reproducible JSON report. The research API and web are available locally. The [iteration plan](docs/product/research-iteration.md) defines their next integration milestone.

## Local start

With Docker Compose running, start the workspace at [127.0.0.1:3000](http://127.0.0.1:3000).

```sh
make up
```

| Command | Purpose |
| --- | --- |
| `make up PAPER=1` | Include the simulated bot. Save the operator token displayed on first use |
| `make status` / `make logs` / `make down` | Inspect, follow or stop the local services |
| `make setup` | Install locked development dependencies and Git hooks with Python 3.12, uv and Node 22 |
| `make demo` | Run the hourly fixture and emit a reproducible backtest report |
| `make ci` | Run the repository validation suite |
| `make stage` | Validate the standalone operations deployment on disposable local Docker services |
| `make docs-check` / `make docs-suggest` / `make compose-check` | Check documentation, find checks for a change or validate Compose boundaries |

The workspace combines Backtesting, Experiments, Bots and Connections. Set alternate ports in `.env` using `.env.example`. See the [local runbook](docs/runbooks/local-development.md) for native development and focused checks.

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
