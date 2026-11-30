# Backend

The FastAPI research application in `apps/research-api` exposes local routes under `/api/v1`. It stores validated dataset content and metadata in SQLite. The Docker entry point upgrades the database before starting the HTTP server.

Dataset registration fingerprints the original bytes and binds them to the source format and instrument. An atomic insert makes retries return the same dataset ID. The original payload stays in the local database. Read routes query metadata without loading the payload. The [local development runbook](../runbooks/local-development.md) defines the HTTP contract.

The Python engine in `packages/engine` owns strategy and replay semantics. The shared use case in `packages/research` owns parameter validation and report generation. A persistent local worker calls this use case for registered datasets. The CLI provides the reference report for parity testing. See the [research iteration plan](../product/research-iteration.md).

The operations API and runner have separate boundaries. See the [operations API](../../apps/ops-api/AGENTS.md), [runner lifecycle](../../apps/runner/AGENTS.md) and [adapter contracts](../../packages/adapters/AGENTS.md).

Backtest submissions use the same manifest identity and parameter rules as the CLI. SQLite persists the queue and the report. The worker processes a single job outside the request and outside a database write transaction. It atomically writes a terminal state and requeues interrupted work when it owns the local lock. See [ADR 0007](../adr/0007-durable-local-research-runs.md).

Walk-forward experiments use the same dataset registry, local worker and reference engine. Their separate persisted resource tracks budgets, progress, cancellation and reports. The final evaluator is an operator-only command outside the API and research volume. See [ADR 0008](../adr/0008-walk-forward-and-final-evaluation.md).
