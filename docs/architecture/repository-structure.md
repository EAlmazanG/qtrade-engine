# Repository structure

```text
apps/
  research-api/    Local research API, market snapshots and job orchestration
  research-web/    Local interface for strategies, parameters and reports
  ops-web/         Independent operations web entry point
  ops-api/         Operations query and command contracts
  runner/          Bot execution contract and lifecycle
packages/
  engine/          Python strategy and replay logic
  adapters/        Provider contracts and historical data loaders
  research/        Research use cases, reports and CLI
tests/fixtures/    Synthetic cases with provenance and expected results
infra/            Images and Compose projects by environment
docs/             Plans, decisions and runbooks
```

Applications depend on shared contracts. Research and operations have separate entry points and dependencies. Adapters translate provider formats, capabilities and errors. Keep downloaded data, local reports, state and credentials outside the tracked tree.

See the [architecture](qtrade-engine.md) for replay, promotion and operations rules and the [local development runbook](../runbooks/local-development.md) for a runnable backtest.
