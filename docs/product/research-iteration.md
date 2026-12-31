# Research MVP · first iteration and next delivery

## First iteration

The first path through the system ingests one hourly OHLC dataset, evaluates a versioned Python threshold strategy, and produces a reproducible JSON report. Kraken spot is the provisional source because its public hourly endpoint supports a local trial with no account. The three reference instruments are BTC/EUR, ETH/EUR and SOL/EUR. Runs are single-instrument, long or flat, in EUR, with explicit quantity and illustrative costs. The reference strategy tests time and accounting semantics.

On 30 November 2026, the public REST sample for each of the three pairs contained 720 consecutive closed hourly candles from 31 October 2026 00:00 UTC through the close at 30 November 2026 00:00 UTC. The adapter dropped one current candle per response. This covers 30 continuous UTC sessions per pair. For the final closed hour, aggregating the public trade records reproduced open, high, low, close, volume and count for each pair. Trade IDs removed duplicates at BTC/EUR pagination boundaries. All three files also ran through the offline CLI. [Kraken REST OHLC](https://docs.kraken.com/api-reference/market-data/get-ohlc-data) · [Kraken Recent Trades](https://docs.kraken.com/api-reference/market-data/get-recent-trades).

On 11 December 2026, two overlapping public REST captures produced 996 continuous closed hourly bars each for BTC/EUR, ETH/EUR and SOL/EUR. All 444 shared hours matched in OHLC, volume and trade count, and 276 new closed hours were retained per pair. All three merged exports replayed through the CLI. Reversing the snapshot arguments produced identical ZIP bytes. [Rolling capture merge](../runbooks/local-development.md#extend-a-rolling-kraken-history).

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

## Third iteration · robust experiments

The CLI and web can submit and inspect bounded walk-forward batches. The worker records progress and cancellations and persists each completed report with all completed, rejected and failed training trials. Each fold compares its training-selected configuration with buy and hold on the same out-of-sample window at baseline and stressed costs. The final evaluator uses a frozen candidate and a separate operator-held receipt ledger. [Architecture and evaluation rules](../adr/0008-walk-forward-and-final-evaluation.md).

The synthetic regression produced four folds and 28 replays with identical CLI and API reports. Altering future prices changes the corresponding validation result while preserving the earlier training trials and selection. The synthetic final window qualifies, and an overlapping evaluation of a retuned candidate is refused by the ledger.

A development run over the previously inspected BTC/EUR quarter used 720 training bars, 168 validation bars, a one-bar gap, 24 warm-up bars, five thresholds and one cost stress. It produced eight folds and 44 replays within a 72-replay upper bound. It returned no qualified candidate under the declared rules. The same arm64 Python 3.12 process took 0.237 seconds for its first run and 0.182 seconds on average across five repeats, peaking at 26.84 MiB across the measurement. Timing covered parsing and simulation and excluded filesystem reads, HTTP, persistence and serialization. This is an application warm-run measurement. The test did not flush the operating system disk cache.

The initial robustness workflow uses the serial engine. The quarterly run does not justify a faster engine or supply a statistical claim about strategy profitability. Deflated Sharpe and probability of backtest overfitting need a suitable experimental design and effective number of trials. Configure a fresh operator-owned final interval before evaluating a real proposal.

## Fourth iteration · supervised paper operations

The separate operations project now runs the dashboard, authorized command API and a single-account simulator driven by the public Kraken hourly feed. It records signals, order intents, outcomes, reconciliation and operator actions. The web gateway gives portal links a stable same-origin route. [Runner architecture](../adr/0009-supervised-paper-runtime.md) · [Deployment and recovery](../runbooks/docker-deployment.md).

In local staging, the public BTC/EUR close at 13:00 UTC on 30 November 2026 produced one simulated entry, observed 14.681 seconds after the hour. Continued polls left it unique. The operator paused, acknowledged cancellation as a separate command, and closed the position. The ledger exported both executions. The measurement is one end-to-end observation and includes the polling interval.

The local recovery drill cut the runner's network and observed stale feed followed by ready state. Both SQLite ledgers restored and reconciled on isolated volumes. A second release remained reachable through the same portal container after the gateway changed IP. Rolling back to the first release preserved the confirmed commands and fills. Chrome verified auditor and operator views. One idle-stage sample showed about 18 MiB for the runner, 22 MiB for the API and 3 MiB for the web gateway.

On 11 December 2026, local staging repeated both workflows after the zero-trade-hour guard. The public Kraken check observed a fresh quote, reported stale data after the feed network was disconnected and recovered a newer quote after reconnection. The simulated account stayed paused and recorded zero fills. The separate deterministic check verified gateway roles, reconciliation after a process crash, the exact ledger, release rollback and restoration of both databases. [Staging procedure](../runbooks/docker-deployment.md#reproduce-a-local-staging-check).

Local staging uses an independent portal fixture and disposable authorization. A deployment to an actual VPS and a live LifeHub link require the corresponding staging setup. This iteration uses the deterministic simulated venue. Exchange-side order handling belongs to the real pilot.

## Current delivery · local research and supervised paper

| Outstanding gate | Evidence required |
| --- | --- |
| US equity feed verification | An authorized local capture with IEX bars and revisions, an archived SIP reference, and a comparison of coverage and decision differences across regular sessions. Keep entitlement denials and gaps visible. See the [Alpaca runbook](../runbooks/alpaca-market-data.md). |
| Strategy qualification | A real-data development report that meets its declared coverage, benchmark, cost stress and risk requirements. Freeze the candidate and score it once against the reserved sample in the operator-controlled evaluator. An accepted receipt is required for promotion. See [ADR 0008](../adr/0008-walk-forward-and-final-evaluation.md). |
| Supervised paper trial | An evidence-linked configuration supported by the paper runner, a protocol registered before the trial, and an accepted report from the completed observation window. See the [paper review procedure](../runbooks/local-development.md#review-a-completed-paper-period). |

The documented local staging and replay checks establish technical readiness for these gates. The live execution adapter, real-money orders, VPS and LifeHub integration remain deferred until the local workflows and strategy validation are complete. See the [product roadmap](project-plan.md) for those later phases.

## Equity data verification

The local [Alpaca workflow](../runbooks/alpaca-market-data.md) captures IEX minute bars and revisions, downloads historical evidence and compares coverage and threshold decisions against SIP over regular US sessions. The real execution and external portal phases remain deferred while research data and strategy validation are developed.

A complete historical US equity minute session can run from a captured ZIP in the local CLI and workbench. A series archive adds a declared calendar and explicit corporate-action input. Synthetic single and multi-session histories verify byte-identical API and CLI reports, including an early close and overnight accounting. Equity walk-forward uses the same session semantics and a dedicated protocol, with synthetic evidence for scoring a later session independently. The final evaluator requires the same archive format, provider and feed as the development archive. See the [local replay workflow](../runbooks/local-development.md#replay-a-us-equity-session).

On 1 December 2026, a local smoke test loaded 3,720 one-minute AAPL bars from ten regular sessions from 16 to 30 November, including the 13:00 New York close on 27 November. It normalized the provider sample directly into engine sessions and replayed 240 simulated fills and seven walk-forward folds. Repeat runs matched and verified next-open prices, commissions and adverse execution adjustments. Replay and walk-forward took 0.175 seconds with the normalized bars already in memory. This technical check used illustrative costs and omitted corporate actions. The provider API, live feed comparison and strategy qualification remain separate checks. [FirstRate Data sample](https://firstratedata.com/i/stock/AAPL) · [Nasdaq market calendar](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule).

The sample's minute file has no adjustment identifier. Use it for format and replay checks. Import an explicitly unadjusted file for accounting or strategy evidence, since the equity engine applies corporate actions separately. [FirstRate Data adjustment conventions](https://firstratedata.com/about/price_adjustment).

Three public LEAN AAPL minute-trade samples from 5, 6 and 9 June 2014 went through the LEAN importer, series packer, local registration API and replay worker. The API and CLI returned identical reports for 1,170 bars. An existing position advanced from one share to seven on the split effective date. The equity mark changed by USD 3.47 from the last pre-split close to the first post-split minute close, matching the underlying prices. [QuantConnect samples](https://github.com/QuantConnect/Lean/tree/master/Data/equity/usa/minute/aapl) · [Apple corporate-action history](https://investor.apple.com/dividend-history/).

## Local strategy catalog

The moving average crossover uses a reusable rolling mean and is available for individual backtests in the CLI and workbench. Replay preserves next-open fills and rebases rolling windows when a declared equity split takes effect. Tests check causal decisions, split handling and API and CLI parity.

On arm64 Python 3.12.12, loading and replaying the 2,208-bar observed BTC/EUR quarter with 10 and 30-bar windows took a median of 8.3 ms across five repeats. A 26,280-bar synthetic hourly series took 104.3 ms and peaked at 28.0 MiB of Python allocations in a separate traced run. The timer starts with data bytes in memory and includes CSV parsing and replay. It excludes disk I/O, HTTP, persistence and report serialization. These measurements track software performance.

## Cross-instrument threshold study

The previously inspected quarterly archives served as development data for BTC/EUR, ETH/EUR and SOL/EUR. Each grid fixed five thresholds at 94%, 97%, 100%, 103% and 106% of the first observed opening. The initial EUR 1,000 account sized the position to about EUR 500 at that opening. All three used 720 training bars, 168 test bars, a one-bar gap, 24 warm-up bars, a two-fill minimum, a 20% drawdown limit and cost stresses of 1.5× and 2×.

| Instrument | Folds with an eligible training trial | Positive base validation folds | Replays / budgeted |
| --- | ---: | ---: | ---: |
| BTC/EUR | 7 of 8 | 5 | 82 / 88 |
| ETH/EUR | 1 of 8 | 1 | 46 / 88 |
| SOL/EUR | 7 of 8 | 4 | 82 / 88 |

No instrument produced a candidate under the declared criteria. Folds without eligible training trials prevent an aggregate comparison over the full horizon. Configurations, dataset checksums and reports are saved in the ignored local research directory. No final evaluation was consumed.

## Moving average walk-forward study

The hourly Kraken workflow supports a grid of fast and slow periods. Each fold initializes the means from earlier warm-up bars, ranks only its training trials, and replays the selected periods under the same benchmark and cost scenarios in validation. A synthetic report verifies that changing a validation candle leaves training and period selection intact. Its frozen candidate verifies the independent evaluator and its warm-up boundary.

The same BTC/EUR, ETH/EUR and SOL/EUR development archives tested 6/24, 12/24, 12/72 and 24/72-bar pairs. Each asset used eight folds and 80 replays, with the same capital and cost assumptions as the threshold study. The compounded validation return trails buy and hold on all three assets. No candidate qualified. No final evaluation was consumed.

The longer development study combined Kraken's 2026 Q1–Q3 archives and verified 6,552 continuous hourly bars per instrument. It reused the four moving-average pairs, training on 1,440 bars and evaluating on 336-bar windows with a one-bar gap. Each asset completed 15 folds and 150 replays. The inputs, configurations, checksums and reports are saved in the ignored local research directory.

| Instrument | Compounded validation return | Buy and hold |
| --- | ---: | ---: |
| BTC/EUR | −14.34% | 2.86% |
| ETH/EUR | −18.36% | 6.48% |
| SOL/EUR | −12.17% | 8.16% |

No candidate qualified and no final evaluation was consumed. [Kraken quarterly archives](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data)

A sensitivity run kept the same data, grid, windows and non-commission assumptions and reselected each fold using the published 80 bp entry-tier taker fee in place of the illustrative 50 bp. At 80 bp, the compounded strategy returns for BTC/EUR, ETH/EUR and SOL/EUR were −23.06%, −23.88% and −19.26%, respectively. The same-cost benchmarks returned +0.99%, +4.79% and +6.52%. The 80 bp scenario applies the rate across the full development interval to measure its impact. [Kraken Pro fees](https://www.kraken.com/pro/fees).

Across each instrument's 15 paired folds at 80 bp, mean strategy-minus-benchmark returns were −1.82 percentage points for BTC/EUR, −2.13 for ETH/EUR and −1.88 for SOL/EUR. Both moving-block sensitivity intervals were below zero for BTC/EUR and ETH/EUR. Both included zero for SOL/EUR. At double costs both intervals were below zero for all three. These are exploratory development diagnostics. [Method and command](../runbooks/local-development.md#walk-forward-experiments).

### Slower crossover study

A new development grid tested 24/120, 24/168, 48/120 and 48/168 hourly periods at the same 80 bp taker commission, with the original 1.5× and 2× stresses. The baseline and slower grid share 14 training and validation windows per asset. The baseline starts 96 bars later in the input so the different warm-up lengths end at the same timestamp. Each slower batch ran 140 replays.

| Instrument | Change in mean turnover per fold | Baseline return | Slower grid return | Buy and hold |
| --- | ---: | ---: | ---: | ---: |
| BTC/EUR | −29% | −20.28% | −19.80% | +3.07% |
| ETH/EUR | −47% | −20.82% | −9.71% | +6.85% |
| SOL/EUR | −40% | −20.82% | −11.34% | +6.72% |

Both exploratory bootstrap intervals for the slower grid's excess return included zero for ETH/EUR and stayed below zero for BTC/EUR and SOL/EUR, at base and double costs. None qualified under the existing rules. The protocol and complete reports are retained locally under the ignored research directory. No final sample was consumed.

The fixed-grid diagnostic evaluated each of the four period pairs across all 14 development validation windows. Every fixed setting trailed equal-notional buy and hold at base and double costs. The 48/168 pair had the smallest losses at base costs, with compounded returns of −14.66% for BTC/EUR, −7.66% for ETH/EUR and −3.82% for SOL/EUR. This retrospective comparison identifies parameter sensitivity after the rolling test. [Diagnostic workflow](../runbooks/local-development.md#walk-forward-experiments).

### Multi-week crossover across market regimes

The full Kraken archive supplied hourly BTC/EUR, ETH/EUR and SOL/EUR data for 2023–2025. Byte-range extraction transferred 7.17 MB and verified the extracted ZIP members against their CRCs. The shared calendar lacked 25 hours. Resetting at gaps and retaining every segment with enough history for two full validation folds yielded 20,638 bars and 35 scheduled folds per instrument across four segments. [Kraken historical OHLCVT archive](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data).

The grid used 72/240, 120/360, 168/504 and 240/672 hourly periods, 60-day training windows and 14-day validation windows. Each segment used a fixed quantity sized from its first opening and the current 80 bp taker fee as a sensitivity scenario. No candidate qualified in any segment. BTC/EUR and ETH/EUR completed all paired validation folds. SOL/EUR had two folds without an eligible training setting and four more with an unaffordable benchmark entry. The protocol, archive metadata and reports are retained locally under the ignored research directory.

An exploratory SOL/EUR fixed-grid comparison sized each window to EUR 500 at its first opening. The benchmark completed all 35 entries at both base and double costs, up from 29 per scenario with the original segment-wide quantity. The 240/672-hour pair beat buy and hold in one of four segments at both cost levels. Every setting trailed the benchmark in the other three. This comparison evaluates sizing and parameter sensitivity on the same development data. [Diagnostic workflow](../runbooks/local-development.md#walk-forward-experiments).

## Hourly reversal development study

A research-only study tested long entries after hourly close-to-close drops of 2% or 3%, with holding periods of six or twelve hours. It reused the known 2026 Q1–Q3 Kraken bars and fifteen forward folds per instrument. The cost model used the published entry-tier 80 bp taker fee, a 10 bp full spread and 5 bp slippage per fill, with 1.5× and 2× cost stress. Protocol, source digests and complete reports are retained under the ignored local research directory. [Intraday cryptocurrency return research](https://www.sciencedirect.com/science/article/pii/S1062940822000833) · [Kraken Pro fees](https://www.kraken.com/pro/fees).

BTC/EUR and SOL/EUR had eligible training selections in 10 and 14 of 15 folds, respectively. ETH/EUR had a selection in every fold, with a compounded base validation return of −7.74% versus +12.93% for equal-notional buy and hold. None qualified. The study consumed no final sample.

## Channel breakout development study

A research-only long-or-flat rule entered when the closing price exceeded the preceding 7- or 14-day high and exited below the preceding 2- or 4-day low. The current candle was excluded from each reference channel, and fills used the next opening. Four combinations were fixed before testing five known development segments, with 53 validation folds scheduled per instrument. The strategy and benchmark used the same EUR 500 reference amount per validation window and the same base and stressed costs. [Technical trading research](https://doi.org/10.1007/s10479-019-03357-1) · [Kraken Pro fees](https://www.kraken.com/pro/fees).

The preregistered rules yielded zero accepted candidates. SOL/EUR in 2026 Q1–Q3 beat buy and hold at base costs (+23.21% versus +11.40%) and double costs (+15.97% versus +4.60%). It was profitable in four of 14 folds and had zero fills in six. Every other complete segment-level comparison trailed buy and hold. The study, including the candidate grid and failed folds, is retained locally. The independent final sample remains reserved.

A separate development study applied the same four settings and cost assumptions to BTC/EUR and ETH/EUR in 2019–2020. A segment needed two full validation folds. Two segments retained 15,902 of 17,544 hours (90.64%) and supplied 36 paired folds per market. The study required 60% interval coverage, at least 12 paired folds, 16 fills and four folds ahead of the benchmark per market and cost scenario. Each fold needed zero rejected strategy orders and drawdown at or below 20%. At every cost level, compounded strategy return needed to be positive and beat the benchmark.

| Market | Base strategy | Base buy and hold | Double-cost strategy | Double-cost buy and hold |
| --- | ---: | ---: | ---: | ---: |
| BTC/EUR | +34.79% | +96.85% | +6.63% | +67.56% |
| ETH/EUR | +19.50% | +122.78% | −7.93% | +89.72% |

Both markets fell short of the benchmark at all three cost levels. The original SOL/EUR observation remains an isolated development result. The preregistered protocol, code and reports are retained locally under the ignored research directory. The protocol SHA-256 is `5317268fdca2ff5784119364005f2deffd6d0fca75d1fb441ec7777997c34f26`.

## Aggregate acceptance on 2021–2022 Kraken data

The preregistered development study used the four multi-week crossover pairs above with 90 days of training, 21 scored days, a one-hour gap and 671 warm-up hours. Starting cash was EUR 5,000, with the same fixed quantity for strategy and benchmark sized to EUR 500 at the first open of the segment. The study charged 80 bp commission, 10 bp full spread and 5 bp slippage per fill, with 1.5× and 2× cost stress. Acceptance required 60% interval coverage and, in each retained segment and cost scenario, at least six validation folds, eight total fills, three folds above the benchmark and a positive compounded return above the benchmark. Each fold had a 20% drawdown cap and required zero rejected strategy orders.

The archive had seven missing common hours. The continuity rule retained one segment of 7,376 hours on both markets, or 42.10% of the scheduled interval. Both markets completed nine paired folds at every cost level. Returns compound the independently reset validation windows.

| Market | Base strategy | Base buy and hold | Double-cost strategy | Double-cost buy and hold | Strategy fills |
| --- | ---: | ---: | ---: | ---: | ---: |
| BTC/EUR | −4.73% | −9.80% | −6.97% | −10.89% | 18 |
| ETH/EUR | −4.17% | −11.87% | −5.75% | −13.12% | 10 |

The study failed the coverage and positive-return criteria. The reports proposed no candidate on either market. The final sample remains reserved. The protocol, configuration and reports are retained locally under the ignored research directory. The protocol SHA-256 is `8aeb5b7c83a7d977093082fc8af35207b284c955e0909b6fca6181fe090330eb` and the configuration SHA-256 is `c15c658d98c0b7de179fbd61f96adbc138846ea4b00cf762cfe471d853ee1ef7`.

A follow-up queried Kraken's public trade history at each missing pair-hour and at one control hour per pair. The first trade at or after each missing hour fell outside it on all 13 queries. Both controls returned trades within the reference hour. The archived gaps therefore match the trade history for this interval. Interpolated candles would add execution opportunities unsupported by the source. Provider responses and their digests are retained locally. [Archive semantics](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data) · [Historical trades endpoint](https://support.kraken.com/articles/360029077772-python-code-to-retrieve-historical-time-and-sales-trading-history-).

## Moving-average hysteresis development study

A fixed symmetric 1% band around the slow mean aimed to reduce entries and exits from small crossovers. The zero-band control and the band each selected among the same four period pairs using training data alone. The engine compared them with a matched EUR 500 position in buy and hold, with EUR 1,000 starting cash in each independently reset validation fold. Base costs were 80 bp commission, 10 bp full spread and 5 bp slippage per fill, with 1.5× and 2× stress. The study reused inspected Kraken hourly bars from four calendar groups spanning 2019 through September 2026.

| Market | Paired folds | Fills with band / zero-band control | Base band / control / buy and hold | Double-cost band / control / buy and hold |
| --- | ---: | ---: | ---: | ---: |
| BTC/EUR | 100 of 100 | 134 / 165 | +27.59% / +43.66% / +134.90% | −30.68% / −32.49% / +49.98% |
| ETH/EUR | 99 of 100 | 137 / 171 | +63.37% / +29.37% / +190.44% | −12.76% / −41.25% / +86.32% |

Returns compound the paired validation folds. One ETH/EUR fold lacked an eligible training setting. At every cost level the band beat buy and hold in one of four calendar groups on each market, below the required three. The fill reductions of 18.8% and 19.9% also fell short of the declared 20%. Neither market qualified. The protocol, study code and full reports remain in ignored local research storage. The protocol SHA-256 is `dca60aac449756b8950bab330f16656261cbd64c1d4ee56f2d58b6f1601794c3`.

## Trend-filtered pullback development study

A long-or-cash rule entered after a six-hour drop of 2% or 3%, held for 12 or 24 hours, and required the current close above its 168-hour mean. The control omitted the trend filter and used the same parameter grid. Each model picked its parameters only from the training window. Validation used matched EUR 500 sizing, EUR 1,000 starting cash and the same costs for both rules and buy and hold. Costs were 80 bp commission, 10 bp full spread and 5 bp slippage per fill, with 1.5× and 2× stress. Inputs covered 2023–2025 Kraken segments, 2026 Q1–Q3 archives and the October–December 2026 rolling REST history.

| Market | Paired / scheduled folds | Base filtered / unfiltered / buy and hold | Double-cost filtered / unfiltered / buy and hold |
| --- | ---: | ---: | ---: |
| BTC/EUR | 73 / 147 | −20.56% / −35.95% / +27.43% | −38.63% / −67.93% / −8.31% |
| ETH/EUR | 103 / 147 | −44.01% / −76.60% / −11.82% | −70.05% / −94.27% / −44.71% |
| SOL/EUR | 120 / 147 | −69.16% / −93.36% / +65.12% | −91.28% / −99.58% / −3.92% |

Returns compound only paired validation folds. Missing training selections breached the requirement for complete pairing on every market. The filtered variant trailed buy and hold at all three cost levels and yielded no candidate. The protocol, study code and reports remain in ignored local research storage. The protocol SHA-256 is `87d8c2128b41de2450ac863ddb3bca3648ecadec9e56df9169422862b6b7ef75`.

## Observed Kraken spread and displayed depth

On 11 December 2026, Kraken's public recent-spread endpoint returned 250 quote updates per pair. The study calculated full spread relative to each midpoint and weighted each returned update equally. Three public order-book snapshots per pair supplied up to 25 levels per side. The estimates walked the displayed book on each side for a base quantity equivalent to EUR 500 or EUR 5,000 at the midpoint. All sampled books had sufficient displayed depth for both amounts. [Kraken recent spreads](https://docs.kraken.com/api-reference/market-data/get-recent-spreads) · [Kraken order book](https://docs.kraken.com/api-reference/market-data/get-order-book).

| Market | Spread sample length | Median full spread | 95th percentile | Maximum full spread | Largest extra cost beyond best quote at EUR 5,000 |
| --- | ---: | ---: | ---: | ---: | ---: |
| BTC/EUR | 11 s | 1.71 bp | 3.73 bp | 3.91 bp | 0.01 bp |
| ETH/EUR | 7 s | 0.82 bp | 2.98 bp | 4.02 bp | 0.76 bp |
| SOL/EUR | 338 s | 3.77 bp | 3.78 bp | 5.68 bp | 1.12 bp |

The sample sits below the 10 bp full-spread assumption used in prior research. Displayed depth describes one source of slippage. These snapshots exclude delay, queue effects, changing liquidity and fees, and cover a short period on one day. Keep the historical assumptions and stress scenarios in place. The protocol, original captures and reproducible summary remain in ignored local research storage. The protocol SHA-256 is `4dc1b6a68e6c3e03fd0694131cbd9ffb71de8b3b95479d87d4c11b44c5462b33`.

## Public OANDA foreign exchange history

The LEAN repository's public hourly samples for EUR/USD and NZD/USD contain bid and ask bars from 1 January 2007 through the last close on 31 December 2018. The local profile verified 74,439 and 74,451 strictly ordered hours, respectively. Their median opening spreads were 1.02 and 3.19 bp. Both archives carried zero quote sizes throughout, so they do not establish displayed liquidity. The LEAN calendar snapshot classified 30,249 EUR/USD hours and 30,048 NZD/USD hours without observations as scheduled closures. During scheduled hours, 481 EUR/USD hours and 670 NZD/USD hours had no quote bar. All observed bars overlapped the regular schedule. These counts describe the selected calendar snapshot across the historical interval. Keep the samples and reports local. This verifies offline quote ingestion and does not qualify a live feed or an FX execution model. [Public OANDA hourly samples](https://github.com/QuantConnect/Lean/tree/master/Data/forex/oanda/hour) · [Local profile](../runbooks/local-development.md#profile-lean-foreign-exchange-quotes).

## Intraday OANDA quote-side development study

A long-or-cash range breakout compared the 10:00 UTC bar close with the previous two bid-bar highs. Four settings varied the required margin and same-day exit hour. Training used 2007–2012 only, and the selected setting was checked on 2013–2018. Both markets selected a 5 bp breakout and a 16:00 UTC exit. The study priced a buy at the next observed ask opening and a sale at the scheduled bid opening. It stressed each side by 1, 2 and 5 additional bp. The benchmark entered on every comparable date at the same times and notional. Positions closed within the day.

| Market | Paired / scheduled dates | Strategy entries on paired dates | Strategy / benchmark at 1 bp per side | Strategy / benchmark at 5 bp per side |
| --- | ---: | ---: | ---: | ---: |
| EUR/USD | 929 / 937 | 55 | −0.66% / −17.35% | −2.82% / −42.99% |
| NZD/USD | 928 / 939 | 84 | −2.27% / −22.89% | −5.49% / −46.79% |

Reported returns compound the paired daily resets. Both strategies lost money at every cost level. NZD/USD also had an entry with no quote at its scheduled exit, which independently failed the data gate. Quote sizes were unavailable and the opening quote timestamp is only precise to the hour. The evidence supports development replay and screening. The protocol, study code and reports remain in ignored local research storage. The protocol SHA-256 is `c1e58b33c27aa6298b38624592b28f88b5645c0377a7bcbf2b999ce8098542e0`.

## US equity trade and quote opening comparison

Three public LEAN sessions supplied 390 paired trade and quote openings each. All opening quotes were two-sided and non-crossed. One-minute alignment preserves the common clock bucket while leaving the first trade and first quote timestamps unresolved.

| Session | Median full spread | 95th-percentile spread | Trade opening outside the paired quote |
| --- | ---: | ---: | ---: |
| AAPL, 5 June 2014 | 1.71 bp | 3.40 bp | 12 of 390 |
| AAPL, 9 June 2014 | 1.07 bp | 2.18 bp | 7 of 390 |
| SPY, 3 August 2023 | 0.22 bp | 0.22 bp | 165 of 390 |

The sample measures the difference between archive representations. Actual next-open execution requires time-aligned quotes, order size and trade or broker evidence. The comparison leaves the existing cost and execution model unchanged. [LEAN equity bar format](https://www.quantconnect.com/docs/v2/lean-engine/data-format/us-equity) · [Local comparison](../runbooks/local-development.md#compare-lean-trade-and-quote-openings).

## US equity daily reversal development study

Public LEAN daily trade samples for AAPL, IBM and SPY contained 5,849 common sessions from January 1998 through March 2021. AAPL's raw prices reflected its June 2014 seven-for-one split. The rule tested the prior session's raw close relative to its own opening and held positions only within the next session. Training used 1998–2006 and validation used 3,525 sessions from 2007–2020. The comparison entered every validation session at the same opening, cost model and order size. [Public LEAN daily samples](https://github.com/QuantConnect/Lean/tree/master/Data/equity/usa/daily) · [Apple corporate actions](https://investor.apple.com/dividend-history/).

AAPL had no eligible training choice. IBM selected a 3% threshold and recorded 43 validation entries, below the required 50. SPY selected a 1% threshold and made 358 entries. Its compounded validation return was +33.99% at base costs and +12.22% at double costs. The always-invested intraday comparison returned −79.15% and −96.35%, respectively, and traded every session. SPY passed the study's development criteria at each cost level.

The original replay sized each order with the execution day's opening. A post-hoc check retained the original threshold and based quantity on the prior close. SPY returned +34.45% at base costs and +12.64% at double costs. Opening gaps sometimes moved the realized spend above the USD 5,000 sizing target. All such benchmark and strategy orders still fit the USD 10,000 account. These scenarios use illustrative costs, selected surviving symbols and trade-bar opens and closes. Verifying auction fills and registering this daily strategy in the supported evaluation and paper workflows remain open. The untouched final sample was outside this study. The local protocol SHA-256 is `a95885688bdc185210cb1bbad9f337c981dd13b7281dfab397151102c2083517`.

See the [research readiness review](research-audit.md) for the local data inventory, statistical limits and prioritized acceptance checks.
