# Backend

The FastAPI research application in `apps/research-api` exposes local routes under `/api/v1`. It stores validated dataset content and metadata in SQLite. The Docker entry point upgrades the database before starting the HTTP server.

Dataset registration fingerprints the original bytes and binds them to the source format and instrument. An atomic insert makes retries return the same dataset ID. The original payload stays in the local database. Read routes query metadata without loading the payload. The [local development runbook](../runbooks/local-development.md) defines the HTTP contract.

The Python engine in `packages/engine` owns strategy and replay semantics. The shared use case in `packages/research` owns parameter validation and report generation. The next delivery connects the dataset registry to a persistent local worker that calls this use case. The CLI provides the reference report for parity testing. See the [research iteration plan](../product/research-iteration.md).

The operations API and runner have separate boundaries. See the [operations API](../../apps/ops-api/AGENTS.md), [runner lifecycle](../../apps/runner/AGENTS.md) and [adapter contracts](../../packages/adapters/AGENTS.md).
