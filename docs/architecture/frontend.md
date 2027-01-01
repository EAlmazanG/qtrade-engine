# Interfaces

The local navigation groups Patterns, Backtesting, Experiments and Compare under Research, Assets and Connections under Market data, Paper bots under Operations and Storage under Settings. The operations image serves the same bot panel at its stable root URL, with its own status route and same-origin gateway. It ships only the operations HTML, CSS and JavaScript. An external portal can link to that URL. The workspace loads the shared panel assets only on the Bots page.

The local facilities use distinct service boundaries. The research worker has no network. The browser sends provider credentials to the local workspace proxy and the dedicated capture service keeps them in process memory. The proxy checks loopback host and request origin for mutations. On the operations side, operators and auditors supply a scoped access token or use the configured access gateway. The browser keeps an entered operations token in component memory until disconnect or navigation.

## Visual conventions

Use the [UX guidelines](ux-guidelines.md) to plan and evaluate changes. The [research review](../product/ux-research.md) records the evidence, trade-offs and proposed agent skill evaluation. The [workspace audit](../product/ux-audit.md) records the first application of the skill.

The first keyboard link moves focus to the page heading. Use one `PageTitle` inside `.research-header` and place `WorkspaceViews` below it when a page has multiple views. List history before creation and keep the current report last. Preserve the active view and keyboard focus when switching. Use the shared field, table, heading and primary action styles in `globals.css`. Both web applications load `apps/research-web/src/app/theme.css`. The standalone image copies it at build time. Keep typography, palette, reading width and spacing there. Use the existing role variables in component styles. Reserve 12 px for metadata, 13 px for labels and supporting text, 14 px for controls and 15 px for body text. Editable fields increase to 16 px on small screens. Page titles scale from 28 to 36 px, sections use 20 px and steps use 17 px. Keep prose within 70ch and let data tables use the available width.

Use the same action name wherever the same form is submitted. Name a preview separately from its final action, especially for permanent deletion. Verify the translated labels at narrow widths and keep technical identifiers intact.

Backtest, experiment and pattern polling waits while the tab is hidden. Returning to the tab triggers the pending read once. Workers continue independently. Pattern history and report reads can be retried without resubmitting a study.

## Local backtest workbench

The history and comparison lists filter loaded reports by instrument, strategy, interval, date or run ID. Loading more reports extends the search without changing the selected comparison. The equity chart spaces bars uniformly, including across market closures. Its scale uses the full set of closes. Use the arrow keys to inspect exact values at each bar.

The workbench uploads and selects registered datasets, renders fields from the strategy schema, and follows persisted runs. It accepts Kraken histories and US equity session ZIPs. Equity inputs use USD and whole shares, and the report reads its currency from the run manifest. The server route proxies the research endpoints to the configured internal API origin. The browser stores the run ID in the page URL and loads that report again after a reload. The downloaded JSON preserves the full ledger and decimal strings. The chart uses numeric projections for display. Opening a fill selects its execution candle. Arrow keys inspect adjacent candles, Shift with an arrow pans, plus and minus zoom, and Home restores the trade view. Candles only hides trade overlays while retaining split markers. A failed candle request can be retried in the same dialog.

History requests one page of completed summaries at a time. Retry keeps loaded pages and repeats the failed request. The editor loads the dataset and strategy catalogs on demand. The equity chart keeps the original series for inspection and draws bucket highs and lows in chronological order between the endpoints.

The comparison page loads two saved run summaries. It shows sample checksums, currency, dates, strategy parameters, execution costs and outcomes alongside links to both full reports. Assign a saved row to A or B, or paste its full ID. Assigning an already selected row to the opposite side swaps the choices. Comparison URLs retain the two run IDs until the user returns to selection. The page identifies matching historical samples and keeps money amounts in their native currencies.

Experiment history filters loaded entries by market, date, status or ID and separates replay progress from validation. The editor retains candidate lists when switching strategies on the same dataset. A validation decision precedes the outcome metrics. **Check validation** reads one report on demand. A completed job can have no validation if all windows were skipped. Expand a row for supporting metrics or enable **Full tables** for side-by-side inspection.

Experiment history loads on demand and can continue from the last successful page after a failed request. The experiments page configures development batches, follows progress and cancellation, and compares validation results under baseline and stressed costs. The optional window presets keep the gap and at least the required indicator warm-up. They divide the remaining history into equal test windows, leaving about two test lengths for training plus any remainder. The preview uses one-based inclusive bar numbers, shows both warm-up ranges and flags unused trailing bars. Presets leave budgets, costs and selection rules unchanged. The report can jump to a failed window and cost scenario using the persisted decision. It reads versioned reports through the same-origin research proxy. Final evaluation runs outside this interface.


In fill details, expand **Visible bars** to set an inclusive, one-based range of at least three bars. Reset returns to the trade. Keyboard and pointer gestures share this range. The selection only changes the chart viewport.

## Connections and paper bots

Connections lets the operator save or clear Alpaca Paper and Massive API credentials for the current capture-service session. A failed change or status check disables dependent controls. Retry reads the session state without resubmitting credentials. The provider count reflects stored credentials only. It does not establish provider access. Exporting one completed regular equity session requires Alpaca Paper credentials and produces a ZIP with Parquet and a manifest. Upload a downloaded ZIP through Backtesting to register it in the separate research volume. The operator can still use the [Keychain launcher](../runbooks/market-data-credentials.md) when onboarding provider credentials outside the web workspace.

The Bots page shows confirmed runner mode, freshness, net account balances, granular commands and paginated audit events. An unavailable state marks the last confirmed values as stale and disables commands until refresh. The runner supplies the position instrument after verifying the saved account configuration. Older accounts can have a null instrument until the runner starts. Command receipts link to the journal. A retry after an uncertain response reuses the same command identifier. Live status uses bounded polling that pauses when the document is hidden. See the [local launch guide](../runbooks/local-development.md) and [independent deployment guide](../runbooks/docker-deployment.md).

The [pattern laboratory](../runbooks/pattern-lab.md) at /patterns runs independent development studies on registered histories. Users can inspect matched results and export JSON for Python strategy development.

New study starts with a history and offers a full scan or a combination of two to four conditions. Switching modes retains the draft and only submits conditions in combination mode. Study history lists queued and completed jobs separately from the editor. The detail view shows the tested signal above its comparison groups.

Patterns lets users combine [events and prior states](../runbooks/pattern-lab.md#timeframes-and-prior-context) across supported timeframes. New studies read horizons and robustness defaults from `GET /patterns/catalog`. Saved study options and result horizons take precedence when revisiting a report. The lab displays a horizon matrix, current queue, paginated history, parent links and a candidate filter. See the [agent workflow](../runbooks/pattern-lab.md#agent-workflow).

The optional [robustness view](../runbooks/pattern-lab.md#robustness-studies) groups results by asset, clock, horizon and direction. The workspace loads a summary followed by the selected finding. Changing selection cancels the previous evidence request. A failed detail read can be retried without resubmitting the study. Full JSON remains available for download. Refinements carry the selected history and study count into the manual editor.

### Instrument search

The research workspace and paper journal share the public display directory in `apps/research-web/public/market-names.json`. Its names come from the reference metadata for the local US universe and the base and quote currencies for spot pairs. Keep share classes separate. Names are display labels only. Unknown symbols retain their original code. Searching the library matches names and codes across asset types, while the study selector searches the selected type. Download suggestions are limited to the supported market and still allow custom equity tickers. Provider requests, exports and stored study keys retain the symbol.

Filter the library by timeframe and eligibility. Click a row or focus its symbol and press Enter to open Patterns for that version. Edit and Backtesting act independently on replay histories. Opening the Backtesting editor does not start a run. A selected series must match the current filters. With no matches the selection actions disappear until the operator changes or clears the filters. An equity download requires Alpaca credentials for the calendar. Massive SIP also requires Massive credentials. Missing credentials prevent that download while public Kraken data remains available. The capture service enforces access at submission.

Experiment and pattern history use `?view=history`. Assets uses `?view=download` and `?view=file`. Back, Forward and refresh restore the view. A URL does not persist unsaved inputs or authorize submission.

### Fee profiles

New manual experiment configurations use the backtest schema defaults of 100 bps spread and 50 bps slippage per side. These are simulation assumptions. Choose the same saved profile in both editors to reproduce custom fees and friction. Filtering available tiers by liquidity role leaves the applied profile unchanged until a new tier is selected. The estimate beside the launch action uses the first close. A shortfall is advisory because entry can occur at another price.


Use **Fee profile** in Backtesting or Experiments to select a published plan or **Manual**. Published plans replace the broker fields and retain the current spread and slippage assumptions. Review both before submitting. Edit the values and choose **Save profile** with a platform and plan name to store all cost fields in the [local research database](backend.md#local-fee-profiles), shared with research agents and other browsers using this service. Reusing the name offers an update or deletion. Profiles are scoped to US equities in USD or spot by quote currency. They contain no account credentials. Replay jobs store the resolved decimal parameters, so later edits cannot reprice a saved run.

The [Kraken Pro](https://www.kraken.com/pro/fees) presets use one selected spot volume tier and liquidity role for both fills. They exclude pair promotions and do not simulate maker queue position. [IBKR Pro](https://www.interactivebrokers.com/en/pricing/commissions-stocks.php) models the US fixed plan or a single monthly per-share tier, including the minimum and cap. [Alpaca](https://alpaca.markets/support/commission-clearing-fees) assumes an eligible self-directed individual cash API account. US estimates include SEC and FINRA TAF sale assessments. They exclude CAT, venue and clearing costs, fee rounding, taxes, currency conversion and account-specific adjustments. Public presets are snapshots. Check the linked schedule and actual account tier before use. Data subscriptions remain separate.

Fee profile history loads on demand in run, experiment and pattern reports. A selected profile is submitted by ID with any required friction and reference inputs. Manual overrides outside that profile are submitted as explicit costs. The history lists distinct equivalent selections, including profiles that have since been removed, and offers a separate JSON download.

**Compatibility** opens the [generated format matrix](backend.md#generated-research-capabilities) in Assets, Patterns, Backtesting, Experiments and Paper bots. It loads only on demand. Narrow screens list supported workflows beneath each history.
