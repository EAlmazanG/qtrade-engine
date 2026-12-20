# Pattern laboratory

Open **Pattern lab** in the local research workspace. Choose a registered development history, enter the estimated all-in round trip in basis points and include prior searches on the same research question in the study count. Enter zero explicitly for a frictionless sensitivity run. Never register the independent final sample here.

Use development data only. The first version studies the native resolution of one history per run. It produces 79 event definitions × 4 horizons. Some events require intraday or session data. Zero events on an incompatible feed convey no evidence. Each instrument, calendar, feed, horizon and resolution defines a separate question.

## Reading the results

- Rows with usable evidence come first, sorted by adjusted p, raw p and pair count. Click a pattern for its observations, censored cases, control return, excursions and positive blocks. Search by pattern or filter by holding period.
- **Net** is the average long return after the supplied fixed cost. **Net hit rate** is the fraction strictly above zero among matched cases. **Excess** subtracts the mean matched control return. The same constant cost cancels from the difference. A positive excess can still lose money.
- **Positive** and **negative** mean the two-sided corrected sign test passes 0.05 and the mean difference agrees with the majority of block signs. Negative means weaker subsequent long returns. **Inconclusive** means the test or direction check failed. **Insufficient** means fewer than 30 matched pairs or 12 non-tied blocks. These minimums are screening choices.
- Download JSON for the input hash, configuration, study fingerprint, event identifiers, estimates and up to five example pairs per row. The UI lists the last 50 submissions. Repeating an identical submission reopens the saved result. Cancelled or failed studies can be submitted again.

## Estimator v1

The signal is available at close t. Measure open t+1 to open t+1+h for h in 1, 5, 10 and 20 observed bars. Favorable and adverse excursions use the highest high and lowest low between entry and the bar before exit, relative to entry. Intraday horizons can include the overnight move. These are isolated observations without capital constraints, variable fees or portfolio accounting.

Use disjoint chronological blocks of 720 hourly bars, 7,800 equity minutes or 252 daily bars. Match each event to the latest earlier non-event in its block with the same prior regime and session offset (UTC hour for crypto, minute in session for intraday stocks, unrestricted for daily data). Leave 140 full bars between control exit and event detection to separate the 120-width history and its 20-bar inputs. Recursive smoothers can retain older information. Neither leg may overlap the previous pair for that row. Exclude unknown prior regimes. Events ending past a block, history or segment boundary count as censored. Remaining unmatched cases have no eligible control. Reset across crypto gaps and at supplied split or dividend boundaries.

Test whether positive and negative block differences occur equally often, dropping tied blocks. Use a two-sided binomial sign test on sums of paired excess within each block. Multiply p by 316 and the declared study count, capped at one. This conservative correction includes unavailable tests. It cannot remove unreported selection, changes of regime, dependence between blocks or confounding from comparing earlier controls with later events. A p-value is neither a success probability nor a test of the size of the mean. Treat all results as exploratory.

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
