# Local development

1. Use Node 22 and Python 3.12. Run `make setup` to install locked dependencies.
2. Run `make demo` for the hourly research fixture. The smaller replay is available with `PYTHONPATH=packages/engine python3 -m qtrade_engine tests/fixtures/next-bar-replay.json`.
3. Run `make up` to start the research web and API at `127.0.0.1:3000` and `127.0.0.1:8000`.
4. Use `make logs` for logs and `make down` to stop the services. Compose preserves the local data volume.

Configure alternate ports in `.env` using `.env.example`. Keep research inputs and reports in ignored `var/`. Use synthetic fixtures in CI.

## Use the local workspace

Select English or Spanish in the navigation. The browser remembers the language on this origin. The standalone operations panel has its own selector. Changing language keeps the current draft and preserves raw event data, identifiers and JSON configuration.

Open the workspace at `http://127.0.0.1:3000`. In **Assets**, **My assets** lists saved histories. **Download or sync** starts a provider download for a new symbol. Choose **Sync** beside a saved history to prefill the symbol. Select the equity feed and dates or fetch the latest supported Kraken window. Each manual sync registers the returned snapshot without appending to or overwriting previous versions. **Import file** opens the separate upload form. Select **Backtest** on a library row to pin its version in the backtest form. **Run history** lists completed backtests. **New backtest** opens a separate form at `/?view=new`. Review the market, dates and strategy before choosing **Run backtest**. Use **Compare** to assign saved reports to A and B. Symbol search updates as you type. Press Escape to clear it. Use the arrow keys to adjust a numeric field or type an exact value. In **Experiments**, choose **New experiment** to set the market and strategy, candidates, validation windows, sizing, execution costs and selection rules. Adjust window sliders or type bar counts directly. **Experiment history** opens previous reports. **Estimated workload** shows planned simulations and processed bars against their limits. **Edit limits** changes the draft budget. Open **JSON** to edit a separate copy. **Apply changes** updates the form after basic structure checks. **Cancel** or Escape discards the copy. The API validates the full specification on submission. The preview shows the first five complete validation windows at most. In **Connections**, choose **Connect** beside Alpaca Paper or Massive. Use **Manage** to update or clear an existing connection. The capture service stores credentials in process memory. Clear them from Connections or restart the capture service. The browser does not persist them in local storage. Under **Export a trading session**, connect Alpaca for the calendar, select the New York trading date and feed, and enter up to five symbols. Massive SIP also requires Massive credentials. Choose **Prepare ZIP** and then **Download ZIP** to save the minute bars and manifest. Changing the selection clears the previous download link.

In both research forms, **Fee schedule** shows public references for Kraken Pro Spot, [Alpaca market data](https://docs.alpaca.markets/us/docs/about-market-data-api) and [Massive stocks](https://massive.com/pricing?product=stocks). Connection status reflects saved credentials, not subscription entitlements. Monthly data prices are separate from trading costs. For Kraken data, both research forms can apply the published Kraken Pro Spot entry-tier taker commission to the draft. The control updates the percentage commission only. Set the minimum commission, spread and slippage for the scenario, and confirm the applicable pair, account tier and fee schedule date. Run separately priced scenarios when comparing historical fees with current fees. [Kraken Pro fees](https://www.kraken.com/pro/fees) · [Platform cost comparison](../product/platform-costs.md).

To enable local paper operations, run `make up PAPER=1`. On first use, save the displayed operator token in your password manager. Its hash and the paper configuration stay in the ignored private `var/local-paper` directory. Enter the token under **Settings → Panel access**. After the role is confirmed, select **Open paper bots**. Return to **Panel access** to disconnect. Reloading or leaving these two pages clears the session. The bot starts paused on a clean paper volume. The standalone operations deployment serves the same bot controls with its existing authentication. Configure its identities independently.

Use `make status` to see which services are running. To switch an active workspace back to research only, run `make down` followed by `make up`.

### Research access and local paper

Backtesting, experiments and report comparison use local datasets. Start with `make up` and use public Kraken history or archives you are authorized to import. These workflows require no broker or exchange credentials. The final evaluation requires an operator-controlled dataset and ledger.

If you choose to collect new US equity data through Connections, Alpaca requires its Paper account API key ID and secret for the configured market-data feed. Massive requires its market-data API key when used as a historical SIP reference. Confirm feed entitlement before collecting data. See the [Alpaca capture runbook](alpaca-market-data.md). Trading permissions and VPS access are outside the local research workflow.

**Sizing a position.** Backtests and experiments estimate one purchase at the first closing price using the configured base costs and starting cash. The estimate includes adverse execution and the buy commission. A shortfall is advisory. The actual next open, cash available after prior trades and stressed costs may differ. The preview never changes quantity or filters trials.

**Reading experiment returns.** Each validation window starts flat with the original capital. Walk-forward return compounds the returns of successive training winners at base costs. The benchmark restarts too. The frequency of the last winner describes parameter stability. Choose **Backtest fixed parameters** to run that proposal continuously over the development history, including training bars. This diagnostic reuses data and cannot establish independent performance.

For a rejected proposal, the summary identifies the first failing window and cost scenario and lists failed aggregate criteria. Inspect each window for all local failures. A passing local check can still fail an aggregate rule. A lower confidence bound equal to the required minimum fails the strict test. Older reports retain their recorded outcomes without reconstructed checks.

In new experiment reports, expand **Estimated sale at each window end** under validation. Compare each strategy and buy-and-hold pair before and after a hypothetical sale at that window’s last close. The estimate uses the row’s cost scenario. A flat position incurs no further fee. Pending signals remain unfilled. The selection rules, drawdown and uncertainty calculations use the original marked returns. Existing reports, including identical requests served from storage, retain their original format.

New backtest reports include a versioned `terminal` valuation. Net return marks inventory at the last close. The hypothetical sale deducts spread, slippage, commissions and applicable sale assessments from marked profit. A null liquidation return means proceeds and available cash cannot cover fees. This estimate leaves fills, pending signals and receivables unchanged. A completed sale counts as one closed trade. Previously saved reports retain their original fields.

Local paper follows new public Kraken hourly bars as they arrive. The bot applies a supported strategy and risk limits to a virtual balance, simulates fills and costs, and records signals, orders and operator actions in its journal. This checks how a strategy and runner behave over elapsed time, including warm-up, stale data and reconnects. Historical replay processes an existing dataset and is the workflow for parameter exploration. Paper fills model execution and cannot establish actual broker fill quality.

The Paper bots page uses a locally generated operator token. The simulator uses the public feed and needs no exchange account. An Alpaca Paper key in Connections authenticates market-data requests to Alpaca. The local paper venue is operated by qtrade-engine.

### Prepare a qualified candidate for local paper

After an accepted final evaluation on real data, the operator can prepare a paper configuration from the frozen candidate and its receipt in the private SQLite ledger. From the repository root, run the following command using the same research Python path as the CLI:

```sh
PYTHONPATH=packages/engine:packages/adapters:packages/research \
  python3 -m qtrade_research.paper_candidate \
  --candidate var/frozen-candidate.json --ledger /operator/private/evaluations.sqlite3 \
  --evaluation-id "$QTRADE_EVALUATION_ID" \
  --max-notional "$QTRADE_PAPER_NOTIONAL" --max-loss "$QTRADE_PAPER_LOSS" \
  > var/paper-candidate.json
```

The generator reads the ledger in read-only mode. It copies the validated parameters and associates the candidate, experiment and evaluation IDs with the configuration. Review the data provenance and explicit risk limits before supplying the file through `QTRADE_LOCAL_PAPER_CONFIG_FILE`. Use a fresh local paper account volume for a different configuration. It starts paused. The hourly Kraken paper runner accepts threshold and moving average strategies with up to 719 closed bars of lookback. Synthetic receipt fixtures verify the handoff during development.

Run `make ci` for the full check suite. For smaller edits, run `make lint typecheck SCOPE=python` or `make lint typecheck test SCOPE=web`. Use `make test SCOPE=api` for API tests or `make test SCOPE=core` for engine and paper operations tests. Run `make stage` to verify the standalone operations deployment in disposable containers.

## Download provider history into Backtesting

Use **Download history** in **Assets**. For US equities and ETFs, choose Alpaca IEX, Alpaca SIP or Massive SIP, enter the symbol and select inclusive New York market dates. Connect Alpaca in **Connections** for the calendar and its own feeds. Connect Massive as well to download its SIP bars. Alpaca accepts up to 31 calendar days per request and Massive accepts up to five market sessions. The importer requires a complete minute series for every selected regular session.

For a single session the simulation starts flat at the open. For a multi-date window, the importer queries Alpaca for splits and cash dividends even when prices come from Massive. The provider filters by processing date, so the query includes a 90-day margin where available and records that policy in the manifest. Unsupported actions stop the download. For an independently checked override, open **Corporate actions for multi-date downloads** and upload an actions JSON object or confirm an empty window. See the [Alpaca corporate action contract](https://docs.alpaca.markets/us/reference/corporateactions-1) and the [actions format](#replay-several-us-equity-sessions). The result is saved and selected in Asset history. For Kraken, choose the supported spot pair to import the public recent hourly window and discard the current open candle during registration. Existing runs continue to reference their original data.

Use **Import file** for archives, daily equity bundles or dates outside the provider's available range.

## Inspect results

A backtest replays one fixed configuration. An experiment selects among candidates on earlier bars and tests the selection on later bars across successive windows. If no candidate qualifies, there is no validation return for that window. Hover, tap or focus a question mark for metric definitions and interpretation. Escape dismisses the explanation.

In **Assets**, choose **Edit** beside a symbol. **Trim** saves a separate version, using inclusive session dates for equities and an exclusive UTC end for hourly data. **Extend** can reuse a wider version in the list. Load more versions if necessary. Kraken hours can also be joined across adjacent or overlapping archives. Missing hours and conflicting prices are rejected. For fresh data, sync recent Kraken hours or download the full US minute range, and the editor checks the requested dates against the new source. If the range cannot be built, the new source remains separate. Daily equity coverage requires an imported daily file and calendar. The original remains available.

**Remove** requires confirmation and moves only that version to **Removed histories**. Restore it there or register identical bytes again. Removal keeps the underlying files and existing report links, so it does not free disk space.

**Assets** compares first and last timestamps on a shared timeline. The lines do not establish gap-free coverage. **Compare** scales each metric across A and B and shows percentage-point differences only for matching samples. **Experiments** separates training trials from validation. Select a window to inspect both tables. Chart costs change only the plotted scenario.

In an experiment report, select a validation window to trace the training candidates and the chosen parameters on later bars. **Compare windows** expands the tables to the current page. The overview compounds base-cost validation returns only.

In a run, click any execution row or activate its **Fill** button with the keyboard. The dialog loads the trade chart on demand. Move between filtered executions with the previous and next controls. Close with Escape or **Close** to return to the original page and filters. Dashed lines mark signal bars and dots mark simulated fill prices. The chart pairs entries and exits before applying ledger filters. Open trades extend to the last available bar. Drag the candles to pan. Zoom with the wheel or pinch around the desired time. Double-click or double-tap to restore the trade. With the chart focused, use arrows to inspect, Shift + arrows to pan, + or − to zoom and Home to reset. With a split in view, candles and execution markers default to the share basis of the last visible bar. Switch to **Original prices** to see historical quotes. The summary and ledger always retain original fill prices. Use **Candles only** to exclude execution prices from the scale. The chart flags splits and groups long ranges into at most 360 candles, preserving the first open, highest high, lowest low and final close. Select the entry or exit price to center that execution. The net equity cursor starts at the first bar close after the fill. Hover, drag or use the arrow keys to inspect other closes. Side and UTC date filters apply only to fills. Rejections and pending signals remain separate.

Enter maximum drawdown as a percentage (20 for 20%). The JSON keeps its decimal ratio (0.20). Experiment training ranks eligible candidates by net return, then lower drawdown, then ascending parameter values. A selected candidate can have a negative training return. Validation uses the saved rules and cost scenarios. Only a proposal from the engine advances to independent testing. Review the projected work before raising a compute limit. Limits apply to the draft only.

In **Bots**, filter the audit journal by event type or select a reference to follow related events. Counts cover only the loaded events. Expand a row for recorded fields and the raw event. Events appear newest first. **Load more** fetches older entries. **Refresh journal** starts at the latest event. CSV export includes all simulated fills regardless of filters.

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

The backtest catalog also includes **Moving average crossover**. Select it in the workbench or pass `--strategy moving-average` on the CLI. Replace `threshold` in the configuration with `fast_period` and `slow_period`, both whole-number strings measured in bars. The fast period must be shorter than the slow period. The strategy waits for a full slow window, then targets a long position when the fast mean exceeds the slow mean. It uses closed prices, with fills eligible from the following bar. For an equity series, a declared split rescales prior prices in the rolling windows on its effective date.

For a Kraken hourly archive, pass `--source-format kraken-ohlcvt` and the headerless CSV for the chosen pair. The archive's filename and provenance establish pair and interval because the rows carry neither field. The adapter rejects unexpected gaps in the continuous hourly sequence. REST input includes a current candle that the adapter excludes. Replay also rejects closed hours without observed trades, since a carried-forward OHLC price cannot establish a next-open fill. [Kraken archive format](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data) · [REST behavior](https://docs.kraken.com/api-reference/market-data/get-ohlc-data).

### Extend a rolling Kraken history

Save repeated public Kraken hourly OHLC responses as immutable JSON files. Merge overlapping snapshots for the same instrument before the older hours roll out of the endpoint.

```sh
python3 -m qtrade_research.kraken_rolling --instrument BTC/EUR \
  --snapshot var/market-data/kraken-initial.json \
  --snapshot var/market-data/kraken-update.json \
  --output var/market-data/kraken-development-history.zip
```

The merge excludes the current candle in each response and requires at least one exactly matching closed hour when extending the series. It checks OHLC, volume and trade count, and rejects gaps, conflicting evidence and zero-trade hours. The ZIP contains the hourly CSV and a manifest with the source digests and time bounds. Retain the original responses, then extract the CSV to replay it using `kraken-ohlcvt` or to prepare comparable histories. This export uses the archive row format and preserves REST provenance. [Kraken REST OHLC](https://docs.kraken.com/api-reference/market-data/get-ohlc-data).

### Prepare comparable Kraken histories

Extract the official hourly CSV for each pair and supply an explicit development interval. This command groups the hours shared by the supplied pairs into continuous segments. It retains coverage and checksums for the sources and exported segments. Short segments remain listed in the manifest, with no files. The end timestamp is exclusive.

```sh
python3 -m qtrade_research.kraken_history \
  --series BTC/EUR var/market-data/XBTEUR_60.csv \
  --series ETH/EUR var/market-data/ETHEUR_60.csv \
  --start 2023-01-01T00:00:00Z --end 2026-01-01T00:00:00Z \
  --minimum-bars 2784 --output var/market-data/development-segments.zip
```

Use the module path from the previous example. Choose the minimum from the warm-up, training, gap and validation lengths in the study protocol. Extract the selected CSVs and register each with `kraken-ohlcvt` or run them directly in the CLI. Keep the ZIP, inputs and any final evaluation material in their designated local storage. [Kraken historical archives](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data).

Use the prepared ZIP directly for a development batch on one instrument.

```sh
python3 -m qtrade_research.experiments run-batch \
  --archive var/market-data/development-segments.zip \
  --instrument BTC/EUR --config var/experiments/config.json \
  --max-replays 350 --max-bar-work 550000 --segment-notional 500 \
  > var/experiments/batch.json
```

The batch verifies member digests and time boundaries, lists skipped segments and checks both the per-experiment and batch budgets before replay. With `--segment-notional`, it sets the order quantity from the first observed opening in each segment and keeps it fixed within that segment. The optional amount is in EUR. The batch resets independently across gaps and returns a separate walk-forward report per segment. Use the reports for development comparisons and keep the independent final sample reserved.

Declare `--minimum-retained-coverage 0.60` before the study to require that replayable contiguous segments span at least 60% of the interval declared in the archive. The command exits with a JSON diagnostic before replay if coverage falls short. On success it records the threshold in the batch identity and reports scheduled, shared, retained and scheduled validation hours. Retained hours include training and warm-up. Scheduled validation hours describe the plan and can include folds where no training setting qualifies.

### Match an hourly pattern archive to execution data

Add `--pattern-archive` to `run-batch` to require the same source digest, instrument and hourly candles across every exported segment, even those too short for the selected windows. The audit checks both times, OHLCV and effective reset boundaries before simulation. It rejects extra observations and records both ZIP digests in the batch identity. Use the original execution CSVs with trade counts. A price-only ZIP cannot authorize a fill.

For a reproducibility check with development data, prepare a single-pair archive with at least 720 bars per retained segment and use the matching price history. Run this command from the repository root with the module path above. Choose the output path outside source control.

```sh
python3 -m qtrade_research.experiments run-batch \
  --archive var/market-data/segmented-dev-2025/BTC.zip \
  --pattern-archive var/market-data/segmented-dev-2025/BTC.pattern.zip \
  --instrument BTC/EUR --config tests/fixtures/segmented-replay.json \
  --max-replays 4000 --max-bar-work 2000000 --segment-notional 500 \
  --minimum-retained-coverage 0.90 --workers 1
```

The [development check](../product/research-audit.md#matched-development-replay) uses fixed synthetic fees and resets inventory and indicators at gaps. It cannot establish historical broker eligibility or uninterrupted portfolio returns.

The report writes JSON to stdout with strategy and cost versions and a run ID derived from the model, exact dataset bytes and parameters. Invalid arguments, datasets or configurations exit with code 2 and a JSON diagnostic on stderr. Returns and drawdown are ratios. Equity marks open positions at each candle close, and drawdown is measured over those marks and starting equity. Gross P&L marks the same fills at their reference prices before fees. Net P&L uses adjusted fills and commissions. A final signal remains pending when no following candle exists. Exchange-specific lot sizes, latency, price increments, and fee rounding require a later execution model.

For US equities, choose **Per share with a cap** under **Commission model** in Backtesting or Experiments. For a JSON backtest or experiment, add `commission_per_share` and `maximum_fee_bps` to the costs object and set `commission_bps` to `"0"`. Use decimal strings. The commission is the greater of the per-order minimum and the rate times executed shares, capped by the stated fraction of executed notional. Spread and slippage remain independent. This models a fixed commission tier. Set the applicable tier explicitly and account for exchange and regulatory charges separately. [Example broker schedule](https://www.interactivebrokers.com/en/pricing/commissions-stocks.php).

Select **Per share with sell assessments** to add a fee on executed sell notional and a capped fee on executed sell shares. In JSON, add `sell_assessment_bps`, `sell_assessment_per_share` and `maximum_sell_share_assessment` to the per-share cost configuration. The report records these amounts separately from the broker commission. Match the rates to the historical period, trade eligibility and broker pass-through terms. The model uses exact decimals and does not apply statement rounding or venue rebates. [SEC Section 31 advisory](https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2) · [FINRA fee schedule filing](https://www.finra.org/sites/default/files/2024-11/NOF-IMM-EFF-FINRA-2024-019.pdf#page=6).

The original entry point still accepts `PYTHONPATH=packages/engine python3 -m qtrade_engine path/to/fixture.json`.

### Replay a US equity session

Download a completed historical session from **Connections**. In **Backtesting**, choose **US equity session ZIP**, enter one symbol in the bundle and upload it. The same ZIP and configuration can run offline from the repository root.

```sh
PYTHONPATH="$PWD/packages/engine:$PWD/packages/adapters:$PWD/packages/research" \
  uv run --project apps/research-api --locked python -m qtrade_research \
  --instrument AAPL --source-format us-equity-session \
  --data var/session.zip --config tests/fixtures/hourly-backtest-config.json
```

The import checks the original manifest and Parquet checksum. It requires a minute bar at every opening in the selected symbol's regular session, including shortened sessions. The report uses USD and whole shares. The historical feed has no receipt timestamps, so the model assumes availability at each minute close. A final signal remains pending.

### Replay several US equity sessions

Put each captured ZIP in one directory and name it after its New York market date, such as `2026-11-27.zip`. Prepare a `series.json` manifest using the regular sessions from your calendar source and corporate actions from your chosen reference. The following values illustrate the file format with synthetic events.

```json
{
  "schema_version": 1,
  "symbol": "AAPL",
  "calendar_source": "Synthetic US regular sessions",
  "sessions": ["2026-11-27", "2026-11-30"],
  "corporate_actions": {
    "source": "Synthetic fixture",
    "splits": [{"effective_date": "2026-11-30", "new_shares": 2, "old_shares": 1}],
    "dividends": [
      {
        "event_id": "fixture",
        "ex_date": "2026-11-30",
        "pay_date": "2026-12-01",
        "amount_per_share": "1"
      }
    ]
  }
}
```

```sh
export PYTHONPATH="$PWD/packages/engine:$PWD/packages/adapters:$PWD/packages/research"
uv run --project apps/research-api --locked python -m qtrade_research.equity_series \
  --instrument AAPL --manifest var/series.json --sessions var/equity-sessions \
  --output var/equity-series.zip
uv run --project apps/research-api --locked python -m qtrade_research \
  --instrument AAPL --source-format us-equity-series \
  --data var/equity-series.zip --config tests/fixtures/hourly-backtest-config.json
```

In the workbench, choose **US equity series ZIP** and upload the same file. The archive accepts up to 252 sessions subject to the 16 MiB upload limit. It must contain every declared session and use one provider and feed. Verify the calendar and corporate actions against their references before packing. Provide empty action lists only when the reference confirms there were no applicable events. Positions and pending signals carry into the next declared market session. Splits and dividend entitlements are applied before opening fills. A dividend on a split date uses the post-split share count.

### Replay US stocks and ETFs on daily bars

In **Asset history**, search by symbol to browse saved versions by latest coverage. Select a version to see its date range and bar count. **Import another version** pre-fills the symbol and format. The uploaded file becomes a new immutable version when its bytes change. Existing backtests and experiments keep their original dataset. Import identical bytes for the same symbol and format to reuse the existing version.

Use an authorized unadjusted LEAN daily trade ZIP for one US symbol. Supply a JSON manifest with a `series` object in the same format as the minute series above. Its `sessions` array declares the replay window. Add a `market_hours` object mapping each session date to its regular opening and closing timestamps with UTC offsets. For example, an early close uses `"2026-11-27": ["2026-11-27T09:30:00-05:00", "2026-11-27T13:00:00-05:00"]`. Source the calendar and corporate actions independently of the trade archive.

```sh
export PYTHONPATH="$PWD/packages/engine:$PWD/packages/adapters:$PWD/packages/research"
uv run --project apps/research-api --locked python -m qtrade_research.equity_daily \
  --instrument SPY --data var/market-data/spy-daily.zip \
  --manifest var/market-data/spy-calendar-and-actions.json \
  --output var/market-data/spy-replay.zip
uv run --project apps/research-api --locked python -m qtrade_research --instrument SPY --source-format us-equity-daily \
  --data var/market-data/spy-replay.zip --config var/spy-config.json
```

Use **LEAN daily ZIP + calendar** in Backtesting to upload the raw LEAN ZIP and the JSON manifest directly. To use a bundle built with the CLI, select **US equity daily series ZIP**. The same dataset can be selected in Experiments. Each bar is one regular session, so lookbacks and experiment windows count trading sessions. The replay uses whole shares in USD and a fixed quantity chosen before the fill. A signal based on the session close is eligible at the following session's reported trade open. This model assumes close-time availability and uses the reported opening price as an execution reference. It does not model auction eligibility or order queue position.

### Profile LEAN foreign exchange quotes

Pass an authorized LEAN hourly OANDA quote ZIP to inspect bid and ask coverage without trading credentials.

```sh
python3 -m qtrade_research.lean_forex_profile \
  --instrument EUR/USD --data var/market-data/eurusd.zip
```

The report checks the original archive and UTC hour order. It retains the feed identity and reports gaps, positive quote sizes and opening spreads. A quote bar has separate bid and ask prices and sizes.

Pass `--calendar PATH` with a local copy of the LEAN market hours database to report gaps during expected sessions separately from scheduled closures. The check uses the instrument's schedule, falling back to the OANDA default when no specific entry exists. An hour is expected if any part of it intersects a regular market session. Calendar timestamps use the exchange's time zone, including daylight saving time. The report records both the calendar digest and entry. A calendar snapshot may differ from actual historical trading hours. [LEAN quote format](https://github.com/QuantConnect/Lean/blob/master/Data/forex/readme.md) · [LEAN market hours database](https://github.com/QuantConnect/Lean/blob/master/Data/market-hours/market-hours-database.json).

### Compare LEAN trade and quote openings

Use the paired trade and quote ZIPs for the same symbol and market date. Supply the verified regular session boundaries with UTC offsets.

```sh
python3 -m qtrade_research.lean_equity_execution_profile --instrument AAPL \
  --trades var/market-data/20140605_trade.zip \
  --quotes var/market-data/20140605_quote.zip \
  --session-open 2014-06-05T09:30:00-04:00 --session-close 2014-06-05T16:00:00-04:00
```

The report matches minutes and lists missing, one-sided or crossed opening quotes. It measures full spread and the signed price difference from the trade opening to the ask for a buy and to the bid for a sell. Trade and quote openings within one minute can refer to different instants. Treat the results as descriptive price evidence for cost scenarios. [LEAN equity bar format](https://www.quantconnect.com/docs/v2/lean-engine/data-format/us-equity).

### Import LEAN equity history

Use an authorized raw QuantConnect LEAN US equity minute trade ZIP for one symbol and market date. Supply the verified regular session boundaries with UTC offsets.

```sh
python3 -m qtrade_research.lean_import \
  --data var/market-data/20140609_trade.zip --instrument AAPL \
  --session-open 2014-06-09T09:30:00-04:00 --session-close 2014-06-09T16:00:00-04:00 \
  --output var/market-data/2014-06-09.zip
```

The importer checks the member name and minute coverage, converts the scaled prices and records the original ZIP digest with the `quantconnect` provider and `lean-us-equity` feed. Register the result as **US equity session ZIP** or combine it with other LEAN sessions using the series workflow above. Supply split and dividend events from an independent reference when packing a series. [LEAN US equity format](https://www.quantconnect.com/docs/v2/lean-engine/data-format/us-equity).

## Register data for local research jobs

The research API container applies pending SQLite migrations before starting. For a native API process, run `make migrate` with the same `DATABASE_URL` as the API. Register a local file and use its returned dataset ID for job submission.

```sh
curl --fail-with-body --silent --show-error \
  -H 'Content-Type: application/octet-stream' \
  --data-binary @tests/fixtures/hourly-backtest.csv \
  'http://127.0.0.1:8000/api/v1/datasets?instrument=BTC%2FEUR&source_format=kraken-ohlcvt'
```

The API validates hourly Kraken archives, saved REST input and US equity session bundles before storing them. The limit is 16 MiB per dataset. A new file returns HTTP 201 and a `Location` header. Repeating the same bytes, instrument and format returns HTTP 200 with the same ID. `GET /api/v1/datasets` lists metadata in dataset ID order and accepts `limit` and `after`. `GET /api/v1/datasets/{id}` returns metadata for a single dataset. Kraken uploads store a private Parquet snapshot and gzip source archive beside SQLite. Equity uploads retain the original checked ZIP in that volume. Dataset read responses contain metadata.

## Job cancellation and retry

Use the job page or POST to `/api/v1/{kind}/{id}/cancel` or `/api/v1/{kind}/{id}/retry` for `runs`, `experiments` and `patterns`. Read the returned status before repeating an action. Cancellation prevents publication of a late result. A running backtest may still finish its current computation. Retry requeues only failed or cancelled jobs with available histories, retains the frozen inputs and ID, and restarts the work from zero. Restore archived inputs first. A completed report remains readable after archival.

The job resource includes `retries` with the previous outcome, UTC retry time and available error or replay count. Identical retries consume no new research variant. Reposting a run or experiment returns the existing job. Reposting an identical failed or cancelled pattern study still requeues it for compatibility. A worker restart automatically requeues interrupted work without counting an explicit retry.

## Run and reopen a backtest

**Compare** shows percentage-point differences only for runs on the same historical sample. Check **Changed assumptions** for differences in execution, availability, order size, cash or fees. When these change alongside strategy parameters, the difference includes their effects too.

Open the research web, register or select a dataset, set the strategy and cost parameters, and run the backtest. The URL gains a run ID. Bookmark or reload that URL to recover the persisted report. The web shows net return, drawdown, costs, equity and executions. **Download JSON** preserves the full report.

For CLI agents, read the field descriptors from `GET /api/v1/strategies`. Submit JSON to `POST /api/v1/runs` with `dataset_id`, `strategy` (currently `close-threshold`) and `parameters` matching the [CLI configuration](../../tests/fixtures/hourly-backtest-config.json). A queued or running submission returns HTTP 202. A repeat of a terminal run returns HTTP 200. Poll the `Location` URL for state and append `/report` to retrieve the CLI-equivalent document after completion. Failures include an `error_code`. Use `make logs` to inspect worker failures by run ID.

In Compose the worker starts automatically. For a native setup, use the same database URL for both processes, apply migrations, and launch the worker with `make worker`.

## Walk-forward experiments

Open **Walk-forward experiments** in the research web. Select a registered development dataset and set the thresholds, window sizes, costs, constraints and budget. Follow or cancel the job from its URL. The report compares the selected strategy with buy and hold per window and cost scenario, and shows each training attempt.

**Cost stress.** Choose **All costs** for a global multiplier. This scales every cost parameter, including fee caps and assessments, as a sensitivity check. Choose **Spread** or **Slippage per side** for additional basis points with the tariff unchanged. For example, `{"name":"wide","component":"spread","add_bps":"10"}` adds five basis points to each side, equivalent to `{"name":"slow","component":"slippage","add_bps":"5"}`. Use one form per scenario. The base case runs automatically. The editor warns about repeated shocks and multipliers on a zero baseline. New reports flag equivalent effective settings in `decision.duplicate_scenarios`. A repeated setting supplies no additional stress evidence. Frozen candidates preserve the selected shocks.

Use **Load moving average example** to switch the experiment configuration to a period grid. For the CLI or API, replace `thresholds` with `period_grid` and remove `threshold` from `parameters`. Each grid entry specifies integer `fast_period` and `slow_period`; the fast period must be shorter than the slow period. Set `warmup_bars` to at least the longest slow period minus one. A frozen moving average candidate reserves its first declared warm-up bars inside the operator-provided final sample. The evaluation receipt covers the entire sample and identifies the first scored bar.

For equities, select a registered session or series. Window lengths are counts of regular-session minute bars, including a partial window within a session when the boundary falls there. A position starts flat at each scored window and warm-up updates only strategy state. Splits and dividends in the scored window use the original session opening boundary. The reports show USD. Hourly volatility and Sharpe are left unset because overnight intervals and intraday minutes have different durations. Use the same corporate-action reference for research and final evaluation.

For offline development, run the synthetic fixture from the repository root.

```sh
export PYTHONPATH=packages/engine:packages/adapters:packages/research
mkdir -p var/experiments
python3 -m qtrade_research.experiments run \
  --instrument BTC/EUR --source-format kraken-ohlcvt \
  --data tests/fixtures/walk-forward-hourly.csv \
  --config tests/fixtures/walk-forward.json > var/experiments/report.json
```

To use the durable worker from an agent, run `python3 -m qtrade_research.experiments queue --help`. Available actions are `submit` with `--dataset-id` and `--config`, `list`, and `status`, `report`, `cancel` or `retry` with `--id`. Commands target the loopback API. Repeating a submission returns the existing job. The API uses `POST /api/v1/experiments` with `dataset_id` and `configuration`. See [job cancellation and retry](#job-cancellation-and-retry) for state transitions.

For an experiment requested from an agent, write down the hypothesis and allowed development dataset before choosing the grid, objective, costs and replay budget. Keep the report ID, failed trials, benchmark, fold results and stress comparisons in the proposal. Report **no candidate** when the gates fail. The synthetic fixture is for checking behavior. It is not market evidence.

For a low-frequency study, declare aggregate acceptance rules in `rules` before running the experiment. Add `validation_minimum_folds`, `validation_minimum_fills`, `validation_minimum_excess_folds`, `final_minimum_bars` and `final_minimum_fills` as integers. In this protocol, `minimum_fills` applies to training and the validation minimum applies across folds. Successful comparisons are required in every fold. Each fold must respect the drawdown cap and have zero rejected strategy orders. Under each cost scenario, the compounded strategy return must be positive and exceed the benchmark. The minimum excess-fold count measures how often strategy return exceeds the benchmark. The frozen candidate carries separate final requirements for scored bars and fills, and the final run must beat the benchmark at every declared cost level. Use a fresh, reserved final interval for each selection process.

To make paired return uncertainty part of aggregate acceptance, set `validation_minimum_excess_lower_95` to a non-negative decimal ratio and require at least 12 validation folds. With `"0"`, both bootstrap lower endpoints must exceed zero under each cost scenario. Decide the threshold before running the experiment. The optional gate uses the existing paired moving-block diagnostic for two- and three-fold blocks. It does not account for searching many strategies or repeated use of the same market period. Reserve the independent final sample as usual.

Run `python3 -m qtrade_research.experiments sensitivity` with the original `--data`, `--config`, `--instrument`, `--source-format` and completed `--report` to replay every fixed grid setting on the same development validation windows. Use `--scenario NAME` to select a configured cost stress. The command checks the experiment identity against the inputs, uses the configured replay and bar budgets, and preserves each trial and benchmark. This retrospective comparison helps identify sensitivity to parameter choices. It produces no candidate or final evaluation receipt.

Add `--joint-diagnostic` to test the fixed grid's maximum mean excess return over the matched benchmark. The diagnostic centers each setting's paired excess and resamples the same contiguous blocks for every setting. It reports a separate upper-tail probability for each of the two- and three-fold block lengths, with 4,000 deterministic draws. It requires at least 12 validation folds, two settings and complete comparisons across the entire grid. The operation has an explicit local work limit. The calculation describes the supplied grid and scenario. It does not account for choices of prior experiments, markets, windows or costs, and it does not qualify a candidate. [Reality-check methodology](https://doi.org/10.1111/1468-0262.00152).

Add `--window-notional 500` to size the strategy and benchmark to the same 500 EUR or USD reference amount at each validation window's first opening. The command rounds down to eight decimal places for crypto and whole shares for equities, then holds the resulting order quantity fixed for that window. Later price changes and execution costs can still affect affordability. The report records both the quote amount and each window's quantity. Venue minimums and fee-currency precision remain outside this research sizing rule.

### Sensitivity to multiple comparisons

In a completed experiment choose a cost scenario, enter **Studies compared** and select **Estimate uncertainty**. Count every development study considered on this sample, including discarded studies, changes of windows or rules and the current study. Use the same predeclared number of cost scenarios across studies, or increase the study count to cover every comparison. The default assumes one study.

The CLI command `python3 -m qtrade_research.experiments diagnose --report var/experiments/report.json --scenario base --searches 5` and `GET /api/v1/experiments/{id}/report/uncertainty?scenario=base&searches=5` use the same calculation. It needs at least 12 consecutive equal-size validation windows with completed strategy and benchmark results. Constant paired differences provide no variation for a sensitivity decision.

The diagnostic estimates a positive mean net return difference over buy and hold. It uses 4,000 deterministic paired moving-block draws for each of two block lengths (2 and 3). The one-sided test centers the differences at zero, takes the larger of the two tail probabilities and applies a Bonferroni correction across the declared studies and all cost scenarios. The sensitivity check requires adjusted p ≤ 0.05, positive lower bounds for both 95% percentile intervals and a positive mean after removing the best window. The intervals themselves are unadjusted. The method assumes weak dependence and a sufficiently stable distribution across folds. [Moving-block bootstrap](https://doi.org/10.1214/aos/1176347265).

This evaluates the walk-forward selection procedure. To evaluate individual fixed settings, use `sensitivity --joint-diagnostic`. Each block length includes `adjusted_p_values` in the same order as the grid, comparing each observed mean with the shared bootstrap maximum. Keep the final sample reserved. Neither diagnostic changes the original candidate decision or accounts for unreported searches, regime changes or data leakage.

### Operator-only final validation

Verify an agent-produced proposal against the original development data and configuration before freezing it. Keep the real final sample and receipt directory under the operator's account outside the research volume, repository and agent sandbox.

```sh
python3 -m qtrade_research.experiments freeze \
  --report var/experiments/report.json --research-data var/experiments/development.csv \
  --research-config var/experiments/config.json > var/experiments/frozen-candidate.json
```

Reserve exact bounds before opening or selecting the held-out file. From the operator's environment, use the same receipt ledger the isolated evaluator will mount. The end is the last close, and the bounds include warm-up bars. The reservation command reads the candidate and ledger.

```sh
python3 -m qtrade_research.experiments reserve-final \
  --candidate var/experiments/frozen-candidate.json \
  --ledger /operator/private/receipts/evaluations.sqlite3 \
  --source-format kraken-ohlcvt \
  --start 2026-12-01T00:00:00Z --end 2027-01-01T00:00:00Z
```

The ledger keeps the first reservation, blocks other candidates from consuming the interval for that instrument, and requires the exact candidate, format and bounds when recording the receipt. An identical reservation returns the same ID. Migrate earlier receipt ledgers by continuing to use the same file. Past receipts remain readable.

```sh
sh scripts/evaluate_holdout.sh LOCAL_RESEARCH_API_IMAGE \
  var/experiments/frozen-candidate.json /operator/private/final.csv \
  kraken-ohlcvt /operator/private/receipts
```

Use the locally built research API image from the same revision. Create the dedicated receipt directory before running the command. The evaluator has no network, reads the two explicitly mounted inputs and writes receipts to the dedicated directory. Equity archive extraction uses temporary container memory. Save the same ledger for subsequent evaluations. The final window must start after the research observations and must not overlap an already scored final interval. The ledger records one final attempt per candidate and source experiment, including rejection. An exact retry returns the existing receipt. Reserve a new interval and run a new development experiment for a retuned candidate. [Architecture and evaluation rules](../adr/0008-walk-forward-and-final-evaluation.md).

For equities, pass the original development ZIP as `--research-data`. The command checks its digest against the report and freezes its provider and feed. The final evaluation requires the same archive format, provider and feed. Regenerate older equity candidates from their completed report and original research ZIP before evaluation. Freezing checks the proposal against the last training winner and verifies the digest of any supplied development archive. Supply both `--research-data` and `--research-config` for full replay verification. For a trusted existing report, `freeze` can still read the report and its required source metadata without repeating the development replay.

### Review a completed paper period

Use the operator's read-only copy of the operations database and the evidence-linked configuration used by the runner. Set hour-aligned bounds with an explicit UTC offset. The end is exclusive.

```sh
PYTHONPATH=apps/runner:packages/engine:packages/adapters \
  python3 -m qtrade_runner.paper_review \
  --ledger /operator/private/operations.sqlite3 --config var/paper-candidate.json \
  --start 2026-12-01T00:00:00Z --end 2026-12-02T00:00:00Z
```

The report covers the observed hour count, gaps, skip reasons, feed and decision delays, unmatched signals and recorded friction for automatic orders. It recomputes the target from the prices the strategy saw and checks matched fills against the expected simulated opening price, quantity and fee. Manual commands remain in the operations journal. Set the observation window and acceptance criteria before starting a candidate in paper. The panel highlights held states such as stale data, insufficient warm-up, reconciliation and active risk limits.

For a supervised trial, record the dates and limits before the start. Choose the minimum execution count for the expected strategy frequency. Keep the protocol and evidence with the operator.

```sh
export PYTHONPATH=apps/runner:packages/engine:packages/adapters
python3 -m qtrade_runner.paper_protocol --config var/paper-candidate.json \
  --start 2026-12-03T00:00:00Z --end 2026-12-17T00:00:00Z \
  --minimum-decision-coverage 0.95 --minimum-matched-executions 3 \
  --maximum-feed-lag-ms 45000 --maximum-decision-lag-ms 60000 \
  --output /operator/private/paper-protocol.json
python3 -m qtrade_runner.paper_review \
  --ledger /operator/private/operations.sqlite3 --config var/paper-candidate.json \
  --protocol /operator/private/paper-protocol.json
```

Protocol review counts running decisions and unchanged positions toward coverage. Paused, missed and held hours reduce decision coverage. The gate checks latency, execution count, unmatched signals and replay discrepancies. It reports `collecting` until the end of the declared interval and then reports `accepted` or `rejected` with the individual checks.

## Long history benchmark

Run `make benchmark` for three repetitions on 100,000 deterministic hourly candles. Use `make benchmark BENCH_ARGS="--bars 250000 --repeats 5"` for a larger sample. Compare runs with the same interpreter, machine and workload. Check both SHA-256 values before comparing timings.

The output separates replay, JSON encoding and the fingerprint of a single training window. The combined median covers replay and encoding only. Input creation, storage, network and browser time are outside the measurement. Each replay uses the same fixed threshold and execution costs.

### Parallel execution and memory

Use `make benchmark BENCH_ARGS="--bars 1000000 --repeats 1"` to measure a million synthetic bars. Peak RSS is the high-water mark of the benchmark process in bytes. Use `make benchmark-parallel` to compare a fixed synthetic workload at process caps of one, two and four. It checks full report hashes and prints the effective count. Run benchmarks on an idle machine. RSS for one process excludes child processes.

The CLI commands `run` and `run-batch` accept `--workers 0` for automatic scheduling (default) or a cap from 1 to 4. Set `QTRADE_RESEARCH_WORKERS` on the local worker to apply the same policy to browser jobs. Restart the worker after changing that setting. Use 1 for the sequential reference. Automatic scheduling keeps small workloads sequential and requires at least 500,000 planned bar evaluations and six evaluations per transferred bar on average. The scheduler caps parallel windows at 200,000 combined bars including warm-up. It falls back to one process when two windows do not fit. This bounds concurrent input counts, not total memory in bytes.

Only independent development windows run in parallel. Each replay keeps chronological order and training selects parameters before validation. Only the parent updates the job, and parallel progress advances when folds finish. Cancellation is cooperative between replays. Prepared archives process segments sequentially and release each dataset before the next. The existing upload limits and independent final evaluation remain unchanged.

## Review and delete local research records

Open **Storage** and choose Backtesting, Experiments, Patterns or Assets. Filter by symbol, date or identifier. Select individual rows or the first 200 available matches. Changing the filter or section clears the selection. Check the identifiers in the confirmation dialog. Escape cancels before submission. Use **Remove** in Assets instead when you need reversible archiving.

Permanent deletion removes the jobs, reports, backtest summaries and job-specific fee references. It preserves saved profiles. Cancel active jobs first. Registered study attempts stay protected to preserve search budgets. Remove dependent studies before their parents and remove all jobs using a history, including external contexts and additional targets, before deleting it. Historical versions are independent.

Agents can read `GET /api/v1/storage/{kind}` for `runs`, `experiments`, `patterns` or `datasets`. After operator authorization send `POST /api/v1/storage/{kind}/delete` with `{"confirm":"delete","revisions":{"<id>":"<revision>"}}` from that inventory. A stale or protected selection rejects the entire batch with HTTP 409. Refresh before deciding again.

The database commit precedes local snapshot cleanup. A nonzero `pending_files` count or an interrupted cleanup can leave orphaned files. Check the selected IDs against the current catalog before any manual cleanup. SQLite can reuse freed pages without shrinking the file. Source downloads outside the managed snapshot directory, backups and paper operations are unaffected.

## Audit active development histories

Run this read-only audit from the repository root with the local workspace running. Keep the output private.

```sh
mkdir -p var/research
docker compose --env-file .env.example -f infra/compose/compose.research.yaml exec -T research-worker /opt/venv/bin/python -m app.modules.history_audit > var/research/history-audit.jsonl
```

Use the same Compose project and environment as the running worker. Check the exit status before using the output. The command loads each active history through the scanner input reader, verifies stored checksums and manifest bounds and reports resets, longest segment and missing calendar evidence. It checks each version independently using the [default robust design](pattern-lab.md#sample-feasibility). Each JSON line contains all supported clocks and horizons. A positive capacity bound permits further screening. Actual matches, calendar provenance, costs and dependence still require evaluation. Overlapping versions must not be added together.
