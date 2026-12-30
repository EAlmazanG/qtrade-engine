# Pattern laboratory

Open **Patterns** in the local research workspace. Choose a registered development history, enter the total entry and exit cost as a percentage and enter the number of previous attempts on the same question. Include discarded variants and external trials. A first scan uses zero previous attempts. The UI converts 0.30% to 30 basis points and adds the current study once. The API still takes basis points and a cumulative count. Enter zero explicitly for a frictionless sensitivity run. Never register the independent final sample here.

Alternatively, select a [fee profile](../architecture/frontend.md#fee-profiles). For minimum or per-share fees enter a reference price and quantity. The estimate uses equal entry and exit notionals, both commissions, one sale assessment, one full spread and two slippage charges. Public profiles start with zero spread and slippage in a fresh lab draft. Adjust these estimates for the instrument. The normalized study stores the fixed rate in basis points. The separate fee history preserves the profile and reference inputs. Editing the total returns to manual mode. Use replay to assess varying order values.

Use development data only. The individual scan studies the native resolution of one history per run. It produces 79 event definitions × 4 horizons. Some events require intraday or session data. Zero events on an incompatible feed convey no evidence. Each instrument, calendar, feed, horizon and resolution defines a separate question.

The [cost preview](../architecture/backend.md#local-fee-profiles) uses the same decimal calculation as agent submissions. When applying a profile to a multi-asset study, confirm the common fixed percentage. Changing a reference order, costs or targets clears the confirmation. Choose **Set costs per asset** after adding a target to give each history its own percentage or reference order. The original cost then applies only to the primary target. Additional histories stay in the same statistical family.

For the API, use either `cost_bps` or `fee_profile` for the primary target. Set `additional_costs` to an object keyed by every history ID in `robustness.additional`. Each value is a rate in basis points or a profile with its own order inputs. For example, `{"<second id>":"12.5","<third id>":{"id":"<saved profile id>","reference_price":"100","quantity":"5"}}`. Omitting the map requests a shared rate. A sized profile requires separate rates. The worker uses the rates frozen at submission even if a profile changes later.

## Registered research plans

Choose **New research plan** before the first scan of a question. Enter a stable question, a total attempt limit and the number of related attempts already made outside this plan. A limit of 12 with 3 prior attempts leaves 9 local variants. The first accepted submission locks both counts. Every test uses the full limit for multiplicity, even when some slots remain unused. Select the same plan across assets, parameters, costs and clocks when they address the same question.

Agents can list the counters with `GET /api/v1/patterns/plans`. Include the following field in the study or capacity request, omitting `studies` or setting it to the same budget.

```json
{"research_plan":{"question":"Does a breakout persist after costs?","budget":12,"external":3}}
```

The service normalizes question case, Unicode and whitespace. Each distinct normalized submission occupies one slot including failed and cancelled jobs. Retries reuse their slot and original lineage. Changing only the parent does not create another test. A linked refinement must retain its parent's budget plan unless the design was locked. A locked design allows no additional variants. To start from an exploratory parent, include its previous count in the external attempts. An exhausted or conflicting plan returns HTTP 409. Capacity previews consume no slots. The job configuration and report record the plan. Search the history by question to inspect variants.

**Exploratory study** retains manual counting. Existing studies are not silently reassigned. The service cannot infer related questions under different names or observe unreported external tests. A count alone does not preregister the exact hypotheses or prevent adaptive reuse of development data. Keep a separate untouched evaluation sample.

### Locked development designs

Use **Lock this design before running** for one fixed study. Record prior attempts, then choose **Lock and analyze**. The report and history show a common family ID. Further exploration from a completed locked study must count its entire budget. A lock establishes what was queued together. It cannot prove the histories were never viewed. Automatic pair selection still depends on discovery data and locks the search rule only. Keep the final evaluation separate.

Agents can submit one to 32 complete study requests as a JSON array to `POST /api/v1/patterns/preregister`. Use the same new research question, parent and plan for all entries. Set `budget` to `external` plus the array length. Omit `preregistration`. The server validates every entry and resolves fees before publishing the jobs in one transaction. Duplicate normalized designs or an incomplete budget reject the batch. The response follows input order. Reordering the same batch preserves all IDs and does not restart cancelled jobs. Use the individual retry endpoint when needed.

Find the full digest in `GET /api/v1/patterns/plans` and in each job's `configuration.research_plan.preregistration` after decoding the configuration string. Each report carries the same identifier in its research plan. Inspect all family members, including failed and cancelled jobs, before drawing conclusions.

## Sample feasibility

Before launching an analysis, inspect the sample check below Validation. Agents can POST the same study design to `/api/v1/patterns/capacity` without prices or costs. For example, send `{"dataset_id":"<history ID>","studies":1,"robustness":{"horizons":[1,5,10,20,50],"all_frames":true}}`. The preview uses metadata only and queues no work. Cost validation still applies at submission.

Each check covers one asset, signal clock and native-bar horizon. It reports the block length, embargo, upper bounds on matched pairs and blocks, and the smallest possible adjusted sign-test probability with unanimous signs. The full sample applies to simple scans. Robust scans use the smaller validation partition. A feasible check only clears necessary size limits. Gaps, context alignment, warm-up, ties and missing signals can reduce usable observations. Automatic pair search shares the optimistic individual bound. Manual combinations need distinct controls.

Linked designs also check the size of each external series. Every matched observation needs one distinct joint reading plus one for each control in both partitions. The lower bound adds indicator warm-up, lag and window length and accounts for fixed-width aggregation. Calendar buckets and early-close daily sessions use a conservative one-bar floor. The `contexts` array lists each series and its minimum and missing native bars. Passing cannot establish that enough closes overlap at the specified age.

The table and API show the optimistic minimum **total native bars** (`minimum_bars`) and shortfall against the selected history (`additional_bars`). The minimum satisfies both pair and block counts, accounting for partial blocks and the rounded 70/30 split. Both fields are null when one match exceeds a block. More data alone cannot resolve that case. These bounds do not guarantee that a provider or the importer can supply that many usable bars.

The separate `review_feasible` flag includes the grouped evidence requirement and external counts for robust scans. A design marked **Descriptive only** cannot pass any listed check. Use it for diagnostics or choose a longer development history. Do not select fewer trials after inspecting outcomes. Report configurations with `evidence_version: 2` distinguish `insufficient` (fewer than 30 pairs or 12 non-tied blocks) from `limited` (the measured block count cannot pass the family correction even with unanimous signs). The adjusted probability is retained for limited rows. Existing reports retain their original labels and IDs. A new submission uses a separate identity for the revised interpretation.

### Measuring coverage across gaps

For original Kraken hourly OHLCVT development files, use an explicit start and exclusive end. Verify each member against its source digest and symbol before running. The CLI accepts up to four distinct pairs and reports aggregate counts without computing forward returns.

```sh
PYTHONPATH=packages/engine:packages/adapters:packages/research python3 -m qtrade_research.pattern_coverage \
  --series BTC/EUR XBTEUR_60.csv --series ETH/EUR ETHEUR_60.csv --series SOL/EUR SOLEUR_60.csv \
  --start 2016-01-01T00:00:00Z --end 2026-01-01T00:00:00Z
```

The diagnostic keeps runs of at least 720 observed hours independently per symbol. Each gap restarts indicators and prevents controls and outcomes from crossing the boundary. The split uses retained bars in chronological order. Each partition counts blocks in observed bars, so separate runs may share one block. The fixed design uses one individual scan across seven clocks and five horizons with the full family correction.

`matched` counts patterns with at least one pair, `with_minimum_pairs` requires 30, and `with_both` also requires enough occupied blocks. `both_periods` counts the intersection across discovery and validation. Block ties, dependence and costs can still prevent confirmation. Filtering short runs changes the sampled market conditions and requires sensitivity checks. Never concatenate segments for continuous execution replay.

## Selecting and relating histories

Choose an asset type, symbol and native timeframe. The selector keeps the current interval if available. Within one instrument and interval it prefers the most bars, then the latest close, then the lowest dataset ID. The version control overrides this choice. Always record the selected ID and checksum. More observations do not guarantee uninterrupted coverage. Higher frames computed from a base history remain separate pattern conditions.

For agents, page through `GET /api/v1/datasets?include_patterns=true&limit=100` with `after=next_cursor`. Group by `instrument_key` and `timeframe`. A new version is not a new independent asset. Exclude `research_only` from simulations. Check the calendar, quote, source, adjustment policy and common period before comparing series.

The following commands run inside the local research worker. The target comes first. The context can be another interval of the same symbol or another instrument. Replace either reference with a full dataset ID to pin the input.

```sh
/opt/venv/bin/python -m app.modules.market_relationship us:AAPL@1m us:AAPL@1d --max-age-minutes 4320
/opt/venv/bin/python -m app.modules.market_relationship us:SPY@1d us:QQQ@1d --max-age-minutes 1440
```

The diagnostic matches the latest context bar closed by the target open, assumes immediate availability at close and uses that context once. It skips reset bars on either side. The default age of zero requires an exact timestamp match. Select an explicit nonnegative tolerance before inspecting results. A 24-hour limit excludes most weekend transitions. No prices are interpolated. The JSON reports coverage, pair count and Pearson correlation of context and subsequent target open-to-close returns. Fewer than three pairs or constant returns yield null.

Use this only to generate hypotheses. It omits costs, latency, significance tests and correction for multiple searches. Log every comparison as a trial. Never use final evaluation data. Multi-asset robustness runs evaluate each asset independently and do not trade one using another as a signal.

## Reading the results

- Rows with usable evidence come first, sorted by adjusted p, raw p and pair count. Click a pattern for its observations, censored cases, control return, excursions and positive blocks. Search by pattern and select a horizon cell. Each bar starts at zero in the middle and scales to the largest absolute visible excess. Color reflects adjusted evidence.
- **Net** is the average long return after the supplied fixed cost. **Net hit rate** is the fraction strictly above zero among matched cases. **Excess** subtracts the mean matched control return. The same constant cost cancels from the difference. A positive excess can still lose money.
- **Positive** and **negative** mean the two-sided corrected sign test passes 0.05 and the mean difference agrees with the majority of block signs. Negative means weaker subsequent long returns. **Inconclusive** means the test or direction check failed. **Insufficient** means fewer than 30 matched pairs or 12 non-tied blocks. These minimums are screening choices.
- Download JSON for the input hash, configuration, study fingerprint, event identifiers, estimates and up to five example pairs per row. History refreshes every five seconds and loads pages of 50 submissions. Repeating an identical submission reopens the saved result. Cancelled or failed studies can be submitted again.

## Estimator v1

The signal is available at close t. Measure open t+1 to open t+1+h for h in 1, 5, 10 and 20 observed bars. Favorable and adverse excursions use the highest high and lowest low between entry and the bar before exit, relative to entry. Intraday horizons can include the overnight move. These are isolated observations without capital constraints, variable fees or portfolio accounting.

Use disjoint chronological blocks of 720 hourly bars, 7,800 equity minutes or 252 daily bars. Match each event to the latest earlier non-event in its block with the same prior regime and session offset (UTC hour for crypto, minute in session for intraday stocks, unrestricted for daily data). Leave 140 full bars between control exit and event detection to separate the 120-width history and its 20-bar inputs. Recursive smoothers can retain older information. Neither leg may overlap the previous pair for that row. Exclude unknown prior regimes. Events ending past a block, history or segment boundary count as censored. Remaining unmatched cases have no eligible control. Reset across crypto gaps and at supplied split or dividend boundaries.

Test whether positive and negative block differences occur equally often, dropping tied blocks. Use a two-sided binomial sign test on sums of paired excess within each block. For individual scans multiply p by 316 and the declared study count, capped at one. This conservative correction includes unavailable tests. It cannot remove unreported selection, changes of regime, dependence between blocks or confounding from comparing earlier controls with later events. A p-value is neither a success probability nor a test of the size of the mean. Treat all results as exploratory.

## Synthetic calibration

Run the development diagnostic from the repository root. It reads no market history, saved study or reserved evaluation sample.

```sh
PYTHONPATH=packages/engine:packages/adapters:packages/research python3 -m qtrade_research.pattern_calibration --seed 42 --repetitions 500
```

This checks inference after matching. Each synthetic block has one observation, a zero-return control and a common cost of 1 bp. Discovery has 70 blocks and validation has 30. A null family draws 79 independent series with zero mean Gaussian differences and a standard deviation of 10 bps. The clustered stress case copies each independent draw into five adjacent blocks. Both cases use the production correction factor of 316 for one horizon, two directions and both periods.

| Seed 42, 500 families | Any raw sign test at 5% | Any adjusted sign test at 5% | Same direction confirmed in both periods after costs |
| --- | ---: | ---: | ---: |
| Independent null | 499 | 2 | 0 |
| Five identical adjacent blocks per draw | 500 | 499 | 33 |

Each column counts a family at most once. In separate paired trials, a single planted long effect with mean +10 bps and standard deviation 10 bps passed both periods in 232 of 500 repetitions. Switching the validation mean to −10 bps with the same innovations gave 0 of 500. These finite simulation frequencies depend on the assumed noise, effect size and sample design. Zero observed errors does not establish zero risk. The exercise excludes detection, matching quality and adaptive searches. Do not interpret these rates as estimates for an instrument.

Robust evidence version 3 adds a second sign check. Sum matched differences over groups of five consecutive native block indices in each partition, preserving gaps and including partial groups. Count wins over non-tied groups. `grouped_adjusted` is the worst family-adjusted probability across both periods and every control, set to 1 for a nonpositive majority or null when any sample lacks enough pairs or groups. The primary grade remains available for exploration. **For review** (`review_ready`) requires a stable long result, positive validation net under the additional cost shock for every control and grouped probability at most 0.05. It grants no trading eligibility. Earlier reports without this check remain unclassified for review.

Before submission, `max_groups` and `review_additional_bars` estimate grouped capacity under ideal matching. Native minimum bars cover the primary screen only. For 316 tests, even perfect signs require 14 groups in each period. A validation set with 30 blocks has at most six groups and cannot qualify.

Repeat the command with `--scale 5` for the larger sample. Counts below compare native confirmations with confirmations also passing the grouped check, before the separate review cost shock.

| Discovery / validation blocks | Independent null | Repeated five-block null | Planted effect | Reversal |
| --- | ---: | ---: | ---: | ---: |
| 70 / 30 | 0 → 0 | 33 → 0 | 232 → 0 | 0 → 0 |
| 350 / 150 | 0 → 0 | 130 → 0 | 500 → 500 | 0 → 0 |

The short sample loses all detection power by construction. The simulated clusters align exactly with the grouping boundaries. Longer or misaligned dependence can survive grouping. Fix the grouping rule before studying outcomes and check dependence separately for the intended market.

### Scanner replay

Run paired hourly OHLCV paths through the production detector, control matching, 70/30 split and grading. Each JSON line records one scenario, grade counts and both effects for the long doji hypothesis.

```sh
PYTHONPATH=packages/engine:packages/adapters:packages/research python3 -m qtrade_research.pattern_pipeline --seeds 3
```

Each seed shares innovations and candle shapes across five paths of 43,200 bars. The design uses one native horizon of one bar, 1 bp of synthetic friction and 316 tests. The null path has independent opening returns. The clustered path triples volatility every other five-block segment. The planted path adds 27 bps after a doji and subtracts 3 bps otherwise, starting at the next open. The reversal path switches that response at validation. The persistent path draws a random response sign every five blocks and can contain temporary predictability.

For seeds 0–2 the long doji was stable on all three planted paths and unconfirmed on all three reversals. No row was confirmed on the null, clustered or persistent paths. These are regression checks. Three seeds cannot measure error rates, and the synthetic gaps between closes and opens do not model execution.

For a paired two-asset check, replace `--seeds 3` with `--linked --seeds 1`. Seed 0 uses 270,720 hourly bars per series, a target doji, a simultaneous closed two-hour doji on the second series and a one-bar horizon. Each path has 2,015 joint validation hits before matching. Only the planted joint effect cleared review (120 matched validation sets, grouped adjusted p = 0.02002 across 328 tests). Reversing the effect preserved discovery results but failed validation. The null, clustered and persistent controls also failed.

When only the target carries information, the combination beats neither-condition observations by 27.82 bps but trails the target alone by 1.15 bps in validation. It correctly fails the incremental test. This single seed exercises the contract. Calibrate dependence and power separately for each proposed market and timing design.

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

Use the [local fee profile API](../architecture/backend.md#local-fee-profiles) to select reproducible execution assumptions for studies, replays and experiments.

Use the local research API under `/api/v1`. The workspace proxies these paths under `/api/research`. Use only registered development histories. Read `GET /patterns/catalog` for current event IDs and `GET /datasets` for input identities. Use `POST /patterns` with the following shape, replacing the placeholder with a real development dataset ID.

```json
{"dataset_id":"<dataset-id>","cost_bps":"8","studies":1,"combination":[]}
```

1. Record the hypothesis, horizon, budget, controls and stopping rule before examining results. Store the returned job ID. Poll `GET /patterns/{id}` until completed, failed or cancelled. Use `POST /patterns/{id}/cancel` to stop. Inspect `GET /patterns?offset=0` for recent work or open `/patterns?study={id}` in the UI.
2. Retrieve `GET /patterns/{id}/report`. The report fingerprint differs from the job ID. Versions 2 and 3 include `candidates`, `config.combination`, `config.parent_id` and per-row `comparator`. Preserve the input SHA, report ID, environment revision and search count in the research record. Version 1 reports remain readable.
3. For an authorized follow-up, submit the completed **job** ID as `parent_id`, a larger cumulative `studies` count and e.g. `"combination":["rising_structure","high_volume"]`. Event ordering is canonical. The screen does not enumerate all combinations. Avoid adding more variants solely because the preceding one failed.
4. For a selected hypothesis, implement versioned Python with frozen IDs. For native events use `set(candidate["events"]).issubset(state.events)`. For contextual combinations instantiate `ContextScanner(source, keys)` from `qtrade_engine.pattern_context` alongside the native scanner. Pass each observation to `match = context.update(state, slot, session_end)` using the worker's session metadata. Require `match.ready and set(keys).issubset(match.names)` with canonical keys. Reset both scanners at segment boundaries. Document the exit, risk and sizing rules. Never load research reports in the trading loop. Add causal, boundary and cost tests. Register through the shared strategy schema and perform a standalone backtest, then walk-forward experiments against simple baselines. Track the study ID, strategy commit, run and experiment IDs together. The Patterns screen tracks studies. Backtesting and Experiments track their own jobs.
5. Reject unstable effects under additional cost, latency or date shifts. Reserve final evaluation for the operator. Never promote automatically from the screen.

## Robustness studies

Enable **Run robustness checks** in step 4. Use this mode for development evidence only. Leave the final evaluation history outside the research workspace. The default quick scan and existing report links retain their original semantics.

Submit the same job with a nested `robustness` object for report v4. For example, use the following settings with the dataset, cost and study count above.

```json
{
  "horizons": [1, 5, 10, 20, 50],
  "all_frames": true,
  "auto_pairs": true,
  "additional": [],
  "stop": 100,
  "target": 200
}
```

- Supply 1–10 increasing unique horizons of 1–250 original bars. The UI converts exit thresholds from percentages to whole basis points (1–9,999). Add up to three distinct instruments of the same source format. Each needs 2–1,000,000 bars. Limit the product of assets, clocks and horizons to 160. The work estimate multiplies total input bars by clocks and horizons, with a factor of four for pair search. Submissions above 80 million estimated visits are rejected. This estimate excludes indicator cost and exit path length.
- Automatic scans evaluate each supported clock separately. Aggregate only closed bars. Skip session-only events on derived frames and reserve 148 derived observations for warm-up. Measure outcomes on original bars even for weekly signals. To combine different clocks or lagged states, submit a manual combination with both automatic flags off.
- Split each instrument chronologically at floor(70% of bars). Carry causal indicator history forward. Match controls and measure exits entirely within each partition. Blocks restart at the split and grow for longer horizons and context. Each asset has independent dates, pair selection and evidence. Cross-asset comparisons are descriptive. A missing row means no matched observations or a pair outside that asset's selection.
- For each discovery clock and horizon, rank events with at least three matched observations by absolute average excess. From the first eight, take up to three pairs in rank order, skipping near duplicates. Report Jaccard overlap of at least 80% with at least three shared occurrences in discovery. Freeze pair identities before comparing validation returns. This bounded heuristic does not search arbitrary sequences or all combinations.
- The correction factor covers the catalog plus three contrasts for every possible pair when automatic pairing is enabled, or the requested manual contrasts. Multiply by horizons, frames, assets, study count, both directions and both partitions. It is an upper bound on the test family. Even 12 non-tied blocks may be insufficient to pass this correction. The [sample check](#sample-feasibility) uses the family-specific minimum and matching bounds.
- A passing direction requires positive average net and positive excess with the adjusted sign test passing for every control in **both** periods. Stable also requires positive validation net at double cost. Sensitive passes both periods but fails the stress cost. Use 0, 5 and 10 bps when the declared cost is zero. Otherwise the scenarios are zero, base and double. Insufficient takes precedence if any comparison lacks the minimum observations. Stable is a screening label, never permission to trade.
- Report mean excess and the median of block mean excess in bps. The central 95% order-statistic interval targets the latter, under independent blocks with a common continuous median. This is a pointwise descriptive interval, unadjusted for selection. It can be unavailable for small samples. Dependence and regime shifts can invalidate these assumptions.
- Long and short use opposing simple price returns on entry notional, each less the supplied cost. Shorts omit financing, margin and stock availability. Validation breakdowns show matched counts and average net by signal year and prior matching regime. Alternative exits examine held bars, charge the same fixed cost and exit at horizon when untouched. Stop gaps fill at the worse open, favorable gaps at the target. An unresolved same-bar tie counts as an ambiguous stop. These diagnostics do not enter the significance test.
- The evidence table compares discovery and validation for each control. An exclamation mark identifies a missed threshold. The block minimum includes the family correction. A dash means unavailable. Evidence filter counts reflect the direction, asset, timeframe, horizon and search before filtering by grade.
- Read `assets[].reports[]` for the split timestamp, native block and separation sizes, searched pairs, overlaps and rows. Each row has parallel `controls`, `discovery` and `validation` arrays. The table shows the weakest validation excess. Cost scenarios, exit reasons and breakdowns are in each row. Legacy `results` stays empty on v4. Preserve the job ID, input hashes, configuration and report fingerprint. Repeated refinement on the validation partition consumes its independence. Use separate untouched data for final evaluation.

## Price-only histories

For development data without a reliable execution calendar, continuous hourly coverage or dividend payment dates, use a pattern archive. The default dataset list excludes these histories. Patterns and Assets request `include_patterns=true`. Assets links price-only rows directly to Patterns. Simulation and experiment workers reject both archive types. Price returns exclude dividends, index levels are references and missing bars are never imputed.

Run `/opt/venv/bin/python -m app.modules.pattern_archive /imports/*.zip` in the local research worker environment with the validated, private input directory mounted read-only. Files are content-addressed. Repeating an import preserves the existing ID. Each ZIP contains the following two members. New US session archives also require `calendar.json`.

- `metadata.json` declares symbol, format (`pattern-hourly`, `pattern-spot-daily`, `pattern-minute` or `pattern-daily`), source description and the original source SHA-256 as lowercase hex. Set daily `kind` to `ETF`, `EQUITY` or `INDEX` for classification across versions. Retain the original bytes and record the venue, timezone, price adjustment convention, calendar version, omissions and any supplementary file hashes.
- `bars.csv` contains ascending, headerless ASCII rows of open and close Unix seconds in UTC, open, high, low, close, volume and a segment-start flag (0 or 1). Validate sessions independently before import. Mark missing sessions, discontinuities and unreliable boundaries with 1. The reader also resets automatically for missing hours and extended daily gaps. Use only observed, closed bars. Limits are 16 MiB per archive, 32 MiB for expanded bars and 250,000 rows per history.

For US daily and minute imports, add `schema_version: 2`, `kind`, `calendar_sha256` (lowercase SHA-256 of the exact calendar bytes), `adjustment: "raw"` and `availability: "assumed_at_bar_close"` to metadata. Use the same `series` and `market_hours` structure as the daily equity replay manifest for `calendar.json`. List every session in order, declare its timestamp bounds with offsets and identify calendar and corporate action sources. Include split ratios and dividend dates. Each session must contain exactly one daily bar or every minute through the declared close. The first bar of a split or ex-dividend session starts a new segment. No adjusted history, delayed data or total-return inference is supported here.

The check establishes agreement with the supplied calendar. It cannot discover a date omitted from both files or establish actual publication times. Independently verify the calendar against the provider and freeze its source before import. Existing archives remain readable. Use `--allow-legacy-calendar` only for exploratory imports without a calendar. New equity archive studies use evidence version 4. A missing digest in `config.calendar_sha256` (quick) or `config.calendars` (robust, keyed by dataset ID) disqualifies the affected target or linked context from review. Treat older equity archive reports without this provenance as exploratory.

Verify the dataset ID, coverage and bar count after registration. Use separate execution-grade data for the eventual strategy replay and reserve a later independent sample.

## Joint conditions from other histories

In **Combine**, select a target event, then **Add another asset or timeframe**. Choose the context history, event or state, signal timeframe and maximum age in minutes. Set the lookback and skipped closes on the context clock. This enables mandatory robustness checks. The target alone supplies entry and exit prices, trading costs, holding horizons and the chronological split. To test a different target, create another study and increment the attempt count.

For the local API, resolve both IDs from the active catalog and send a request like this to `POST /api/v1/patterns`. Replace the placeholders with full IDs. The target needs a current trigger. A context can consist entirely of a state.

```json
{
  "dataset_id": "<target-id>",
  "combination": ["doji"],
  "contexts": [
    {
      "dataset_id": "<context-id>",
      "condition": "rsi_above_50@base:1:0",
      "max_age_minutes": 0
    }
  ],
  "cost_bps": "5",
  "studies": 1,
  "robustness": {"horizons": [1, 5]}
}
```

- Use 2–4 total conditions. Each external entry needs a distinct instrument and native interval pair with overlapping coverage. Another version of the same series cannot count twice. Use the existing target conditions for derived frames on one history. Independent replication (`additional`) and automatic scans are separate study modes.
- The target decision uses the latest context update available by its close. Zero age requires simultaneous closes. Positive tolerances up to 10,080 minutes are explicit assumptions about freshness. Choose them before inspecting results. No publication delay is assumed. The first eligible target decision consumes each aligned update once, even when a rule is false. Missing, stale, reset and unwarmed readings are excluded from both signals and controls. This can leave very few observations on different calendars. The embargo scales up for longer context lookbacks using nominal bar durations.
- Report v5 records the source IDs and hashes in `config.context_sources`. A linked key has the form `symbol|native interval|condition`. Panel counts `aligned` and `joint_hits` are ordered discovery then validation. Each horizon and direction compares the full conjunction to no conditions, each component alone and, for three or four components, each leave-one-out subset. All controls must be available for the same target event.
- `joint_adjusted` is the maximum of the multiplicity-adjusted block sign p-values across all controls and both partitions. An unfavorable direction or nonpositive mean excess contributes 1. This intersection-union test requires every contrast to pass 0.05. It returns null if any contrast has fewer than 30 matched pairs or 12 non-tied blocks. The grade also checks net returns and cost stress. The test screens for incremental predictive information under the block assumptions above. It cannot establish causation, a formal interaction coefficient or a probability of future profit.
- Count all attempted symbols, source combinations, lags, ages and frame variants in `studies`, including discarded trials. Save the original job ID and use `parent_id` for refinements. Previously saved v1–v4 jobs keep their existing identifiers.

### Additional research clocks

Use `pattern-minute` for prefiltered US regular-session observations and `pattern-spot-daily` for UTC spot days, including weekends. Register them through the same local archive command as the other pattern inputs. The producer must check exchange sessions, holidays and early closes, mark missing sessions and corporate action boundaries, and discard incomplete observations. Calendar-backed archives close a daily aggregate at the declared early close. The legacy reader checks minute alignment within 09:30–16:00 New York time and treats shortened sessions as incomplete. It resets on intraday gaps. Spot days start at UTC midnight and use seven-day weeks. Missing bars are never filled. These inputs are restricted to signal research. Inspect coverage, matched samples and independent blocks before drawing conclusions from short intraday windows.
