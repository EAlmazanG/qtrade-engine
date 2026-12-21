# Interfaces

The loopback-only workspace groups Backtesting, Experiments, Bots and Connections under one navigation. The operations image serves the same bot panel at its stable root URL, with its own status route and same-origin gateway. It ships only the operations HTML, CSS and JavaScript. An external portal can link to that URL. The workspace loads the shared panel assets only on the Bots page.

The local facilities use distinct service boundaries. The research worker has no network. The browser sends provider credentials to the local workspace proxy and the dedicated capture service keeps them in process memory. The proxy checks loopback host and request origin for mutations. On the operations side, operators and auditors supply a scoped access token or use the configured access gateway. The browser keeps an entered operations token in component memory until disconnect or navigation.

## Local backtest workbench

The workbench uploads and selects registered datasets, renders fields from the strategy schema, and follows persisted runs. It accepts Kraken histories and US equity session ZIPs. Equity inputs use USD and whole shares, and the report reads its currency from the run manifest. The server route proxies the research endpoints to the configured internal API origin. The browser stores the run ID in the page URL and loads that report again after a reload. The downloaded JSON preserves the full ledger and decimal strings. The chart uses numeric projections for display.

History requests one page of completed summaries at a time. The editor loads the dataset and strategy catalogs on demand. The equity chart keeps the original series for inspection and draws bucket highs and lows in chronological order between the endpoints.

The comparison page loads two saved run summaries. It shows sample checksums, currency, dates, strategy parameters, execution costs and outcomes alongside links to both full reports. Comparison URLs retain the two run IDs. The page identifies matching historical samples and keeps money amounts in their native currencies.

The experiments page configures development batches, follows progress and cancellation, and compares validation results under baseline and stressed costs. It reads versioned reports through the same-origin research proxy. Final evaluation runs outside this interface.


## Connections and paper bots

Connections lets the operator save or clear Alpaca Paper and Massive API credentials for the current capture-service session. It downloads completed regular equity sessions as a ZIP with Parquet and a manifest. Upload a downloaded ZIP through Backtesting to register it in the separate research volume. The operator can still use the [Keychain launcher](../runbooks/market-data-credentials.md) when onboarding provider credentials outside the web workspace.

The Bots page shows confirmed runner mode, freshness, net account balances, granular commands and paginated audit events. A command retry after an uncertain response reuses the same command identifier. Live status uses bounded polling that pauses when the document is hidden. See the [local launch guide](../runbooks/local-development.md) and [independent deployment guide](../runbooks/docker-deployment.md).

The [pattern laboratory](../runbooks/pattern-lab.md) at /patterns runs independent development studies on registered histories. Users can inspect matched results and export JSON for Python strategy development.

New study starts with a history and offers a full scan or a combination of two to four conditions. Switching modes retains the draft and only submits conditions in combination mode. Study history lists queued and completed jobs separately from the editor. The detail view shows the tested signal above its comparison groups.

Patterns lets users combine [events and prior states](../runbooks/pattern-lab.md#timeframes-and-prior-context) across supported timeframes. It displays a horizon matrix, current queue, paginated history, parent links and a candidate filter. See the [agent workflow](../runbooks/pattern-lab.md#agent-workflow).

The optional [robustness view](../runbooks/pattern-lab.md#robustness-studies) groups results by asset, clock, horizon and direction. Refinements carry the selected history and study count into the manual editor.
