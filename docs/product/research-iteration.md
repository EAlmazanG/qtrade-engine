# Research MVP · first iteration and next delivery

## First iteration

The first path through the system ingests one hourly OHLC dataset, evaluates a versioned Python threshold strategy, and produces a reproducible JSON report. Kraken spot is the provisional source because its public hourly endpoint supports a local trial with no account. The three reference instruments are BTC/EUR, ETH/EUR and SOL/EUR. Runs are single-instrument, long or flat, in EUR, with explicit quantity and illustrative costs. The reference strategy tests time and accounting semantics.

On 30 November 2026, the public REST sample for each of the three pairs contained 720 consecutive closed hourly candles from 31 October 2026 00:00 UTC through the close at 30 November 2026 00:00 UTC. The adapter dropped one current candle per response. This covers 30 continuous UTC sessions per pair. For the final closed hour, aggregating the public trade records reproduced open, high, low, close, volume and count for each pair. Trade IDs removed duplicates at BTC/EUR pagination boundaries. All three files also ran through the offline CLI. [Kraken REST OHLC](https://docs.kraken.com/api-reference/market-data/get-ohlc-data) · [Kraken Recent Trades](https://docs.kraken.com/api-reference/market-data/get-recent-trades).

The REST comparison verifies recent data. Follow-up archive and streaming checks are recorded below. A synthetic cross-format fixture checks normalization while allowing CI to run offline. [Kraken historical archives](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data).

The provider's public documentation describes downloading and using the files in code. Keep original snapshots, longer archives and generated reports local under `var/`. Obtain the applicable permissions before distributing provider data or using it commercially. CI uses synthetic examples. [Kraken API terms guidance](https://docs-legacy.kraken.com/api/docs/guides/global-intro/).

The [architecture decision](../adr/0006-local-replay-boundaries.md) and [local runbook](../runbooks/local-development.md) capture the model and its verification. Broker selection and production eligibility follow the [platform evaluation](platform-evaluation.md).

## Second iteration · local API and web

The research workbench can register or select a dataset, render fields from the strategy catalog, submit a backtest and display the resulting report. The report URL survives a page reload. The API stores the job, manifest and report in SQLite. The network-disabled worker and the CLI share validation, simulation and run identity. The synthetic fixture compares API and CLI report bytes. See [ADR 0007](../adr/0007-durable-local-research-runs.md).

### Data coverage and performance

- The 2026 Q3 Kraken archive supplied 2,208 consecutive UTC hourly bars per pair for BTC/EUR, ETH/EUR and SOL/EUR, from 1 July through the close on 1 October. The adapter checked the continuous 24/7 calendar. The quarterly archive and the recent REST OHLC window do not overlap. Reconstructing the archive's final hour from the public REST Trades endpoint matched OHLC prices and trade counts on all three pairs. Raw differences in recorded volume were 2.5 × 10⁻¹⁵ BTC, 2 × 10⁻¹⁴ ETH and 1.2 × 10⁻¹² SOL. [Quarterly archive](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data) · [Kraken Trades](https://docs.kraken.com/api-reference/market-data/get-recent-trades).
- A close from the live SOL/EUR one-minute WebSocket feed matched REST OHLC, volume and count. This verifies a sampled close across interfaces. Measure sustained delays, revisions and the hourly live boundary in the later paper phase. [Kraken WebSocket OHLC](https://docs.kraken.com/exchange/api-reference/spot-websocket-v2/ohlc).
- Thirty sequential BTC/EUR runs over the quarterly archive took 0.228 seconds and peaked at 27.64 MiB in the local arm64 Python 3.12 process. The timer included replay and input parsing and excluded HTTP, database writes and JSON serialization. The independent Backtrader comparison is recorded in [ADR 0006](../adr/0006-local-replay-boundaries.md).

Keep source files and generated results local. Keep the final evaluation dataset outside the research volume and the inputs exposed to the workbench. CI uses synthetic fixtures.

## Next delivery · robust experiments

Build parameter batches and walk-forward evaluation around the same single-run use case. Persist the experiment configuration, windows, benchmark and failed trials. Keep the final evaluation sample outside the optimizer's access and verify the restriction before accepting an automated search. Compare run IDs and metrics with the reference implementation before introducing any faster simulation path.
