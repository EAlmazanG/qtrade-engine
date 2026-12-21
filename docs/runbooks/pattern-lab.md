# Pattern laboratory

Open **Patterns** in the local research workspace. Choose a registered development history, enter the total entry and exit cost as a percentage and enter the number of previous attempts on the same question. Include discarded variants and external trials. A first scan uses zero previous attempts. The UI converts 0.30% to 30 basis points and adds the current study once. The API still takes basis points and a cumulative count. Enter zero explicitly for a frictionless sensitivity run. Never register the independent final sample here.

Use development data only. The individual scan studies the native resolution of one history per run. It produces 79 event definitions × 4 horizons. Some events require intraday or session data. Zero events on an incompatible feed convey no evidence. Each instrument, calendar, feed, horizon and resolution defines a separate question.

## Reading the results

- Rows with usable evidence come first, sorted by adjusted p, raw p and pair count. Click a pattern for its observations, censored cases, control return, excursions and positive blocks. Search by pattern and select a horizon cell. Each bar starts at zero in the middle and scales to the largest absolute visible excess. Color reflects adjusted evidence.
- **Net** is the average long return after the supplied fixed cost. **Net hit rate** is the fraction strictly above zero among matched cases. **Excess** subtracts the mean matched control return. The same constant cost cancels from the difference. A positive excess can still lose money.
- **Positive** and **negative** mean the two-sided corrected sign test passes 0.05 and the mean difference agrees with the majority of block signs. Negative means weaker subsequent long returns. **Inconclusive** means the test or direction check failed. **Insufficient** means fewer than 30 matched pairs or 12 non-tied blocks. These minimums are screening choices.
- Download JSON for the input hash, configuration, study fingerprint, event identifiers, estimates and up to five example pairs per row. History refreshes every five seconds and loads pages of 50 submissions. Repeating an identical submission reopens the saved result. Cancelled or failed studies can be submitted again.

## Estimator v1

The signal is available at close t. Measure open t+1 to open t+1+h for h in 1, 5, 10 and 20 observed bars. Favorable and adverse excursions use the highest high and lowest low between entry and the bar before exit, relative to entry. Intraday horizons can include the overnight move. These are isolated observations without capital constraints, variable fees or portfolio accounting.

Use disjoint chronological blocks of 720 hourly bars, 7,800 equity minutes or 252 daily bars. Match each event to the latest earlier non-event in its block with the same prior regime and session offset (UTC hour for crypto, minute in session for intraday stocks, unrestricted for daily data). Leave 140 full bars between control exit and event detection to separate the 120-width history and its 20-bar inputs. Recursive smoothers can retain older information. Neither leg may overlap the previous pair for that row. Exclude unknown prior regimes. Events ending past a block, history or segment boundary count as censored. Remaining unmatched cases have no eligible control. Reset across crypto gaps and at supplied split or dividend boundaries.

Test whether positive and negative block differences occur equally often, dropping tied blocks. Use a two-sided binomial sign test on sums of paired excess within each block. For individual scans multiply p by 316 and the declared study count, capped at one. This conservative correction includes unavailable tests. It cannot remove unreported selection, changes of regime, dependence between blocks or confounding from comparing earlier controls with later events. A p-value is neither a success probability nor a test of the size of the mean. Treat all results as exploratory.

## Reuse in Python

```python
from qtrade_engine.scanner import PatternScanner

scanner = PatternScanner()
for bar in closed_hourly_utc_bars:
    state = scanner.update(bar, slot=bar.opened_at.hour)
    if "break_up" in state.events:
        print(state.reading.available_at, state.measures.atr)
```

Use a fresh scanner at each segment boundary. For stocks supply session metadata as in the local worker. Only consume observations available at the decision time. Keep future returns and report rankings outside strategy code. Register a separately versioned Python strategy and validate it with the [backtest and experiment workflow](local-development.md).

Version 1 uses the [research definitions](../product/technical-research.md) with these conventions. Prior efficiency below 0.25 defines a range, otherwise use the sign of the 20-bar return. EMA crosses use 20 and 50 bars. RSI crosses back through 30 or 70. Strong trend starts on ADX crossing above 25. Relative volume must exceed 1.5. A channel event is any new 20-bar extreme by close. The scanner omits flat current candles from shape labels. A break must clear the prior level by 0.1 prior ATR on the crossing bar. Only the latest break in each direction is tracked until the first retest, failure or expiry. Opening range events use the first 30 minute bars. Session gaps compare the supplied open with the prior close. The library emits observations only.

## Combinations and candidates

Choose **Combine** and select two to four conditions. Defaults require simultaneous events on the original bars. Unselected labels are unrestricted.

### Timeframes and prior context

Version 3 accepts event IDs and `event@frame:window:lag` in the same combination. For example, on hourly data use `["doji","doji@4h:3:1","trend_up@1d:1:0"]`. At each hourly doji, skip the latest completed four-hour bar, check the three preceding four-hour bars for a doji and require an uptrend at the latest daily close. A zero lag includes a bar closing at decision time. Check the example pairs for the most recent matching close of each condition.

- Use the catalog for supported frames and states. Require a current event on the shortest selected frame. Windows span 1–50 completed bars and lag skips 0–50 bars in that condition's frame. Repeated events on the same frame need disjoint windows. States use one close and can be lagged. They describe a regime, EMA ordering, RSI level or ADX strength. Crossings remain one-time events.
- Hourly crypto uses UTC boundaries and Monday weeks. Equity minutes aggregate from the session open. Daily aggregates honor early closes and partial intraday intervals are discarded. With daily equity input, skip the first calendar period for each derived frame and publish weekly or monthly context only when the first bar of the next period closes. Gaps, opening ranges and VWAP events require the native frame.
- The shortest frame sets the decision clock. Higher readings persist until a new completed reading becomes available. Returns, embargo and block size count original bars. The embargo scales with history requirements and frame size. Rare combinations may leave too few matched pairs or blocks for inference. Explicit native regime conditions remove the prior regime matching constraint to avoid conditioning on the tested regime itself.

### Reading comparisons

Compare the joint event against none of the selected events, each selected event alone and, for three or four components, every subset obtained by dropping one. Each row uses the same joint observations for a given horizon. Match the latest eligible observation of each exact subset using the same embargo, segment, block, previous regime and session offset as above. Exclude the entire observation if any control is missing. Eligible control counts show how often a control was available before this exclusion. Controls for different contrasts may overlap each other. Do not treat contrasts as independent replications.

Count the full individual screen plus the additional contrasts at every horizon. With two, three or four selected events the family sizes per declared study are 328, 344 and 352. Include all previous searches, including abandoned branches and outside trials. This is a conservative screening convention, not a complete audit of adaptive selection.

**Candidates** requires positive mean net return and a positive adjusted finding against every required control at that horizon. It flags incremental association for review. It does not estimate a causal interaction, future success probability or independent predictive performance. Read the matched count, cost and stability before proceeding. Empty shortlists are valid outcomes.

## Agent workflow

Use the local research API under `/api/v1`. The workspace proxies these paths under `/api/research`. Use only registered development histories. Read `GET /patterns/catalog` for current event IDs and `GET /datasets` for input identities. Use `POST /patterns` with the following shape, replacing the placeholder with a real development dataset ID.

```json
{"dataset_id":"<dataset-id>","cost_bps":"8","studies":1,"combination":[]}
```

1. Record the hypothesis, horizon, budget, controls and stopping rule before examining results. Store the returned job ID. Poll `GET /patterns/{id}` until completed, failed or cancelled. Use `POST /patterns/{id}/cancel` to stop. Inspect `GET /patterns?offset=0` for recent work or open `/patterns?study={id}` in the UI.
2. Retrieve `GET /patterns/{id}/report`. The report fingerprint differs from the job ID. Versions 2 and 3 include `candidates`, `config.combination`, `config.parent_id` and per-row `comparator`. Preserve the input SHA, report ID, environment revision and search count in the research record. Version 1 reports remain readable.
3. For an authorized follow-up, submit the completed **job** ID as `parent_id`, a larger cumulative `studies` count and e.g. `"combination":["rising_structure","high_volume"]`. Event ordering is canonical. The screen does not enumerate all combinations. Avoid adding more variants solely because the preceding one failed.
4. For a selected hypothesis, implement versioned Python with frozen IDs. For native events use `set(candidate["events"]).issubset(state.events)`. For contextual combinations instantiate `ContextScanner(source, keys)` from `qtrade_engine.pattern_context` alongside the native scanner. Pass each observation to `match = context.update(state, slot, session_end)` using the worker's session metadata. Require `match.ready and set(keys).issubset(match.names)` with canonical keys. Reset both scanners at segment boundaries. Document the exit, risk and sizing rules. Never load research reports in the trading loop. Add causal, boundary and cost tests. Register through the shared strategy schema and perform a standalone backtest, then walk-forward experiments against simple baselines. Track the study ID, strategy commit, run and experiment IDs together. The Patterns screen tracks studies. Backtesting and Experiments track their own jobs.
5. Reject unstable effects under additional cost, latency or date shifts. Reserve final evaluation for the operator. Never promote automatically from the screen.
