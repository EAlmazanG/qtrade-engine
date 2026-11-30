# Research MVP · first iteration and next delivery

## First iteration

The first path through the system ingests one hourly OHLC dataset, evaluates a versioned Python threshold strategy, and produces a reproducible JSON report. Kraken spot is the provisional source because its public hourly endpoint supports a local trial with no account. The three reference instruments are BTC/EUR, ETH/EUR and SOL/EUR. Runs are single-instrument, long or flat, in EUR, with explicit quantity and illustrative costs. The reference strategy tests time and accounting semantics.

On 30 November 2026, the public REST sample for each of the three pairs contained 720 consecutive closed hourly candles from 31 October 2026 00:00 UTC through the close at 30 November 2026 00:00 UTC. The adapter dropped one current candle per response. This covers 30 continuous UTC sessions per pair. For the final closed hour, aggregating the public trade records reproduced open, high, low, close, volume and count for each pair. Trade IDs removed duplicates at BTC/EUR pagination boundaries. All three files also ran through the offline CLI. [Kraken REST OHLC](https://docs.kraken.com/api-reference/market-data/get-ohlc-data) · [Kraken Recent Trades](https://docs.kraken.com/api-reference/market-data/get-recent-trades).

The REST comparison verifies recent data. Archive and live streaming parity remain qualification gates. A synthetic cross-format fixture checks normalization while allowing CI to run offline. [Kraken historical archives](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data).

The provider's public documentation describes downloading and using the files in code. Keep original snapshots, longer archives and generated reports local under `var/`. Obtain the applicable permissions before distributing provider data or using it commercially. CI uses synthetic examples. [Kraken API terms guidance](https://docs-legacy.kraken.com/api/docs/guides/global-intro/).

The [architecture decision](../adr/0006-local-replay-boundaries.md) and [local runbook](../runbooks/local-development.md) capture the model and its verification. Broker selection and production eligibility follow the [platform evaluation](platform-evaluation.md).

## Next delivery · local API and web

1. **Qualify data for research.** Choose a longer contiguous archive window, compare same-hour OHLCV across archive, REST and streaming where they overlap, and record calendar, gaps, feed delays and revision behavior. Keep the final evaluation partition inaccessible to the optimizer and research agent.
2. **Connect the local API.** Use the shared research use case for parameter validation and result generation. Accept a registered dataset identifier and validated parameters. Run work outside request handlers and persist the manifest, job state and report under the existing local research boundary. Verify repeated submission, restart and typed failure states before exposing jobs to the web.
3. **Connect the local web.** Render the strategy parameter schema and present the run ID, ledger, costs, equity and drawdown. Cover loading, validation errors and failed jobs. Use the synthetic scenario to check that the API, web and CLI show the same metrics and identify the same run.
4. **Measure before optimizing.** Time a representative history and record peak memory. Compare the deterministic replay with a candidate simulator on the same fixtures before adopting a new engine or adding vectorized execution. Record any trade-off in model fidelity. Add batches and walk-forward after single runs are reproducible through the UI.

The next delivery is complete when a local user can select a registered dataset, run a backtest, reload the page and retrieve the same report by ID. The same inputs through the CLI must produce the same run ID, fills and metrics.
