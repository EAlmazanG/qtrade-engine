# Local development

1. Use Node 22 and Python 3.12. Run `make setup` to install locked dependencies.
2. Run `make reference` for the original synthetic replay, or `make research-backtest` for the hourly research fixture.
3. Run `make dev-up` to start the research web and API at `127.0.0.1:3000` and `127.0.0.1:8000`.
4. Use `make dev-logs` for logs and `make dev-down` to stop the services. Compose preserves the local data volume.

Configure alternate ports in `.env` using `.env.example`. Keep research inputs and reports in ignored `var/`. Use synthetic fixtures in CI.

## Run a local backtest

Copy the [synthetic configuration](../../tests/fixtures/hourly-backtest-config.json) to `var/btc-run-config.json` and adjust it to the instrument and the experiment. From the repository root, save a public Kraken hourly response and run the same offline path as the fixture. Keep the report alongside the exact configuration and input for reproducibility.

```sh
mkdir -p var/market-data
curl --fail --silent --show-error \
  'https://api.kraken.com/0/public/OHLC?pair=XBTEUR&interval=60' \
  -o var/market-data/kraken-XBTEUR-hourly.json
PYTHONPATH=packages/engine:packages/adapters:packages/research \
  python3 -m qtrade_research --instrument BTC/EUR --source-format kraken-ohlc-rest \
  --data var/market-data/kraken-XBTEUR-hourly.json --config var/btc-run-config.json
```

Threshold, cash and minimum commission use the quote currency. Quantity uses the base asset. Use decimal strings. Commission is the greater of the configured minimum and the traded amount times the rate. Half the spread plus slippage adjusts each simulated fill in the adverse direction.

For a Kraken hourly archive, pass `--source-format kraken-ohlcvt` and the headerless CSV for the chosen pair. The archive's filename and provenance establish pair and interval because the rows carry neither field. The adapter rejects unexpected gaps in the continuous hourly sequence. REST input includes a current candle that the adapter excludes. [Kraken archive format](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data) · [REST behavior](https://docs.kraken.com/api-reference/market-data/get-ohlc-data).

The report writes JSON to stdout with strategy and cost versions and a run ID derived from the model, exact dataset bytes and parameters. Invalid arguments, datasets or configurations exit with code 2 and a JSON diagnostic on stderr. Returns and drawdown are ratios. Equity marks open positions at each candle close, and drawdown is measured over those marks and starting equity. Gross P&L marks the same fills at their reference prices before fees. Net P&L uses adjusted fills and commissions. A final signal remains pending when no following candle exists. Exchange-specific lot sizes, latency, price increments, and fee rounding require a later execution model.

The original entry point still accepts `PYTHONPATH=packages/engine python3 -m qtrade_engine path/to/fixture.json`.

## Register data for local research jobs

The research API container applies pending SQLite migrations before starting. For a native API process, run `make api-migrate` with the same `DATABASE_URL` as the API. Register a local file and use its returned dataset ID for job submission.

```sh
curl --fail-with-body --silent --show-error \
  -H 'Content-Type: application/octet-stream' \
  --data-binary @tests/fixtures/hourly-backtest.csv \
  'http://127.0.0.1:8000/api/v1/datasets?instrument=BTC%2FEUR&source_format=kraken-ohlcvt'
```

The API validates hourly Kraken archive or saved REST input before storing it. The limit is 16 MiB per dataset. A new file returns HTTP 201 and a `Location` header. Repeating the same bytes, instrument and format returns HTTP 200 with the same ID. `GET /api/v1/datasets` lists metadata in dataset ID order and accepts `limit` and `after`. `GET /api/v1/datasets/{id}` returns metadata for a single dataset. Raw files stay in the local SQLite volume and are omitted from read responses.

## Run and reopen a backtest

Open the research web, register or select a dataset, set the strategy and cost parameters, and run the backtest. The URL gains a run ID. Bookmark or reload that URL to recover the persisted report. The web shows net return, drawdown, costs, equity and executions. **Download JSON** preserves the full report.

For CLI agents, read the field descriptors from `GET /api/v1/strategies`. Submit JSON to `POST /api/v1/runs` with `dataset_id`, `strategy` (currently `close-threshold`) and `parameters` matching the [CLI configuration](../../tests/fixtures/hourly-backtest-config.json). A queued or running submission returns HTTP 202. A repeat of a terminal run returns HTTP 200. Poll the `Location` URL for state and append `/report` to retrieve the CLI-equivalent document after completion. Failures include an `error_code`. Use `make dev-logs` to inspect worker failures by run ID.

In Compose the worker starts automatically. For a native setup, use the same database URL for both processes, apply migrations, and launch the worker with `make research-worker`.
