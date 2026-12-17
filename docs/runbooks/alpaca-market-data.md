# Alpaca equity feed verification

Use the local research CLI to collect short sessions and compare IEX with consolidated SIP. This workflow checks feed coverage, candle closes, revisions and threshold signals. It does not submit orders or estimate strategy P&L. Use the [local replay workflow](local-development.md#replay-a-us-equity-session) to backtest a complete historical minute session. The comparison remains the separate check for feed coverage and revisions.

## Access

For an account on macOS, use the [operator Keychain launcher](market-data-credentials.md). For CLI development with local test credentials, create an [Alpaca Paper Only account](https://docs.alpaca.markets/us/docs/paper-trading) and provide its Market Data API credentials to the local process through `APCA_API_KEY_ID` and `APCA_API_SECRET_KEY`. Keep the credentials out of command arguments, logs and Git. Test entitled feeds explicitly. Alpaca documents historical SIP access without a paid subscription for sufficiently old requests, but Paper Only credentials may be restricted to IEX. The CLI reports a denied SIP request and preserves the feed identity. If SIP is denied, use Massive Stocks Basic as the end-of-day SIP reference. Preserve the reference provider in the manifest because the eligibility rules for trade aggregation can differ. [Market Data FAQ](https://docs.alpaca.markets/us/v1.1/docs/market-data-faq)

Use the exchange date in New York, even when collecting from another time zone. The collector gets the official regular-session bounds including early closes from the calendar API and stores its results in UTC. Choose new output directories under the ignored local data tree for each session and source. [Market calendar](https://docs.alpaca.markets/us/reference/legacycalendar)

## Capture and compare

Run these commands from the repository root with a closed date for historical downloads and an upcoming or open session for live capture. Pass one to 30 distinct symbols. Repeat for several sessions before choosing a feed.

```sh
export PYTHONPATH=packages/engine:packages/adapters:packages/research
session=2026-11-30
out="var/market-data/alpaca/$session"

# Start before the regular open. The process stays active until a minute after the close.
uv run --project apps/research-api --locked python -m qtrade_research.alpaca capture \
  --date "$session" --symbols AAPL MSFT VTI --output "$out/iex-live"

# Run after the session and the historical SIP entitlement delay.
uv run --project apps/research-api --locked python -m qtrade_research.alpaca history \
  --date "$session" --symbols AAPL MSFT VTI --feed sip --output "$out/sip-history"
uv run --project apps/research-api --locked python -m qtrade_research.alpaca history \
  --date "$session" --symbols AAPL MSFT VTI --feed iex --output "$out/iex-history"

# Set illustrative thresholds before inspecting the comparison. Amounts are in USD.
uv run --project apps/research-api --locked python -m qtrade_research.alpaca compare \
  --iex "$out/iex-live" --sip "$out/sip-history" --interval 15m \
  --threshold AAPL=200 --threshold MSFT=400 --threshold VTI=250
```

For the Massive fallback, supply `MASSIVE_API_KEY` locally and wait until after midnight in New York. Download to a new directory and pass it as `--sip` when comparing. Alpaca credentials still provide the session calendar. Massive Basic includes historical minute bars with a rolling two-year window and five API calls per minute. [Massive Basic](https://massive.com/pricing) · [Minute aggregates](https://massive.com/docs/rest/stocks/aggregates/custom-bars)

```sh
uv run --project apps/research-api --locked python -m qtrade_research.alpaca history \
  --date "$session" --symbols AAPL MSFT VTI --feed sip --provider massive \
  --output "$out/sip-massive-history"
```

Every snapshot pairs Zstandard Parquet with a manifest containing the session, feed, raw adjustment policy, collection interval and checksum. REST downloads page through one regular session at a time. IEX capture records the receipt time of each minute bar and revision and resubscribes after a transient disconnect. A graceful interrupt saves a marked partial capture. After a reconnect the collector leaves any gap visible. [Historical bars](https://docs.alpaca.markets/us/reference/stockbars) · [Real-time bar and revision channels](https://docs.alpaca.markets/us/docs/real-time-stock-pricing-data)

For an authorized local CLI process, `history-series` bundles one symbol across an inclusive date range of up to 31 calendar days. It uses Alpaca's regular-session calendar, including shortened sessions, and stores the original session evidence inside the output ZIP. Supply `--actions` as a JSON file containing the `corporate_actions` object described in the [series replay workflow](local-development.md#replay-several-us-equity-sessions). The collector leaves the destination uncreated if any declared market session lacks complete minute coverage. Select **US equity series ZIP** to register the output in the workbench. [Alpaca Paper market calendar](https://docs.alpaca.markets/us/v1.4.2/reference/getcalendar-1)

```sh
uv run --project apps/research-api --locked python -m qtrade_research.alpaca history-series \
  --start 2026-11-27 --end 2026-11-30 --symbol AAPL --feed sip \
  --actions var/equity-actions.json --output var/aapl-series.zip
```

Compare `15m`, `1h` or `1d` windows anchored at the session open. The last window ends at the market close. A signal uses the last minute of the window if present. For live IEX it uses the newest revision received by the decision time, five seconds after the window by default. Missing minutes remain visible and may reflect no trades, feed coverage or connection gaps. Historical bars have no observed receipt time. The consolidated comparison describes the archived SIP result and cannot establish what SIP had published at the decision time. Using the historical IEX snapshot instead gives a separate archived feed comparison.

For two to 31 completed comparison pairs, use `compare-series` with the same interval, decision delay and thresholds. Add a `--pair IEX_DIR SIP_DIR` option for each distinct market date. Each pair must contain the same symbols, and the IEX origin and SIP provider must remain consistent across the series.

```sh
uv run --project apps/research-api --locked python -m qtrade_research.alpaca compare-series \
  --pair var/market-data/alpaca/2026-11-27/iex-live var/market-data/alpaca/2026-11-27/sip-history \
  --pair var/market-data/alpaca/2026-11-30/iex-live var/market-data/alpaca/2026-11-30/sip-history \
  --interval 15m --threshold AAPL=200 --threshold MSFT=400 --threshold VTI=250
```

The report sums missing minutes, revisions and comparable or disagreeing windows per symbol. Its denominators include shortened sessions and incomplete windows. It lists interrupted captures and preserves every session report with both snapshot IDs and the observed decision-time coverage.

Review sample coverage, close differences and comparable windows before interpreting signal disagreement. Keep provider data and derived reports local, and confirm the applicable licence before reusing the feed for execution.
