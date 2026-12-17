# ADR 0010. Local market snapshots and execution records

## Decision

Store normalized research candles in immutable Zstandard Parquet files and read them with embedded DuckDB. Keep SQLite for the instrument catalogue, snapshot manifests, jobs and reports. The research API publishes the files on the research volume. The offline worker reads them through a process-local DuckDB connection. Each registered dataset has one instrument, one interval and one Parquet file with time-ordered row groups. Add calendar partitioning when a measured query or ingestion pattern needs it.

Keep OHLCV decimals as lossless text in this schema to preserve every value accepted by the Kraken adapter. Use UTC timestamps for bar opening, closing and assumed availability. Kraken hourly snapshots lack a historical delivery timestamp. Version 1 models availability at bar close and stores that assumption in the manifest. The simulator makes a decision after the close and fills at the next open under the existing execution model.

Keep transactions and durable audit events on the operations volume. Project fills into a typed SQLite execution table in the same transaction as the source journal event. Decimal strings retain their original precision for reconciliation and exports. The paper account ledger remains on its private volume. Container diagnostics use rotation independently of the trading journal.

Consider PostgreSQL for transactions when multiple services need to write concurrently, a process must access the store remotely, or measured contention justifies it. Research and operations retain their independent storage and permissions.

## Consequences

The existing dataset and job IDs use the source digest and remain reproducible across migration. Snapshot manifests also pin the normalized schema version and file checksum. New uploads and the backfill archive the source bytes in gzip. A correction creates a new dataset identity, so a past job still references the same input. Keep immutable files alongside their SQLite metadata when backing up research.

The catalogue separates assets, instruments, venue listings and observed venue rules. The current adapter supports Kraken spot pairs. Rule observations retain the time, symbol, tick size, lot precision and minimum order values reported by Kraken, with a checksum for the saved response. The observation time specifies when the rules were seen. The exchange's actual effective date may be unknown.

See the [database runbook](../runbooks/database-migrations.md) for migration and recovery.

## US equity session imports

Register one symbol from a historical regular-session ZIP. Keep the provider, feed and session provenance in the original manifest inside the archived ZIP. The registry and run manifest pin the archive checksum. The worker verifies it before replay. The model requires complete minute coverage and records close-time availability as a historical assumption. An equity run uses USD and its own model version. Existing hourly Kraken identifiers and report bytes retain their format.

A series ZIP records a declared calendar, corporate-action reference and individual historical session ZIPs. Registration checks that every declared session appears exactly once and that provider and feed stay constant. The same checksum pins the full series. The equity engine carries positions across those sessions and applies declared split and cash dividend events before the first fill of the affected session.
