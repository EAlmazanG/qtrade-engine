# Backend

The FastAPI research application in `apps/research-api` exposes local routes under `/api/v1`. It stores dataset metadata and jobs in SQLite and reads normalized market history from Parquet. The Docker entry point upgrades the database before starting the HTTP server.

Dataset registration fingerprints the original bytes and binds them to the source format and instrument. An atomic insert makes retries return the same dataset ID. Kraken imports archive the original payload in gzip and publish immutable Parquet. Equity imports retain the original checked ZIP containing the source manifest and Parquet. Both store the market files in the private research volume. Read routes query metadata. See [ADR 0010](../adr/0010-local-market-snapshots.md) and the [local development runbook](../runbooks/local-development.md).

The dataset resize endpoint accepts a source ID and a half-open UTC range. It validates derived bytes through normal registration. Daily versions retain the LEAN archive with a narrowed calendar. Minute series retain the selected session bundles and applicable corporate actions. Hourly versions use closed Kraken OHLCVT rows and require identical trade counts, volume and prices on overlapping bars. Equity extensions must preserve the provider, feed, sessions and corporate actions on the original range. Visibility updates only the catalog flag. The default listing excludes removed histories and the archived listing supports recovery. Direct ID reads remain available for reproducible replay.

The Python engine in `packages/engine` owns strategy and replay semantics. The shared use case in `packages/research` owns parameter validation and report generation. A persistent local worker calls this use case for registered datasets. The CLI provides the reference report for parity testing. See the [research iteration plan](../product/research-iteration.md).

The worker commits completed reports and their compact summaries in one transaction. `GET /api/v1/runs/summaries` pages through completed summaries by run ID without loading the equity curve or ledger. The individual summary route reads the same record.

The local `GET /api/v1/runs/{run_id}/candles?start=0&stop=100` route reads the completed run’s verified snapshot. The zero-based range excludes the stop index. It returns decimal OHLC strings, a grouping step and absolute split indices. The optional `adjusted=true` applies visible splits before grouping and returns `adjustments` with each absolute index and decimal price factor for earlier fills. The default preserves raw prices. Price charts use report timestamps and fetch only the requested range. Snapshot verification still reads the source on the server.

The local experiment worker can spawn a bounded pool for development windows. Children receive the training and validation windows for one fold, execute inside the same decimal context and return results to the parent for ordered aggregation. The scheduling cap is independent of report identity. See [parallel execution and memory](../runbooks/local-development.md#parallel-execution-and-memory).

The strategy catalog includes the close threshold and moving average crossover. The run manifest stores the strategy version and its immutable parameters. The worker starts fresh strategy state for every replay. Walk-forward and isolated final evaluation support both strategies on hourly Kraken data and on imported US equity minutes. The protocol ID distinguishes the execution model and strategy family. Daily equity experiments use v2 to distinguish individual trials from intraday replays in walk-forward evaluation, fixed grids and final samples. Earlier daily reports remain readable. Rerun a v1 daily experiment and freeze its candidate again before final evaluation. Moving average reports store their selected periods and warm-up.

The operations API and runner have separate boundaries. See the [operations API](../../apps/ops-api/AGENTS.md), [runner lifecycle](../../apps/runner/AGENTS.md) and [adapter contracts](../../packages/adapters/AGENTS.md).

The local capture application uses the existing historical market-data adapters. It holds credentials in memory, serves one completed equity session per request and writes evidence to its own volume. The loopback workspace proxies the capture routes. See [ADR 0011](../adr/0011-market-data-credential-boundary.md).

Backtest submissions use the same manifest identity and parameter rules as the CLI. SQLite persists the queue and the report. The worker processes a single job outside the request and outside a database write transaction. It atomically writes a terminal state and requeues interrupted work when it owns the local lock. See [ADR 0007](../adr/0007-durable-local-research-runs.md).

Walk-forward experiments use the same dataset registry, local worker and reference engine. Their separate persisted resource tracks budgets, progress, cancellation and reports. The final evaluator is an operator-only command outside the API and research volume. See [ADR 0008](../adr/0008-walk-forward-and-final-evaluation.md).

The [pattern laboratory](../runbooks/pattern-lab.md) uses a separate research_pattern_jobs queue. POST /api/v1/patterns accepts dataset_id, cost_bps and studies. The worker polls cancellation during scanning and matching, recovers interrupted studies at startup and publishes results only for a running job. GET /api/v1/patterns/{id}/report returns the versioned report.

Report v2 supports canonical same-close combinations and a completed parent ID without schema changes. Report v3 adds [closed timeframe conditions](../runbooks/pattern-lab.md#timeframes-and-prior-context), the decision clock and matched close timestamps. The [pattern workflow](../runbooks/pattern-lab.md#agent-workflow) documents discovery, polling and comparison semantics.

The optional [robustness plan](../runbooks/pattern-lab.md#robustness-studies) uses the existing pattern queue and report column. Version 4 processes histories sequentially, includes all input digests and keeps the original job identity for requests without the plan.
