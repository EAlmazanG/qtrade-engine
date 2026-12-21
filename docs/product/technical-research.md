# Technical pattern research plan

This proposal extends the [version 1 toolkit](../architecture/technical-analysis.md). The existing engine covers SMA, EMA, Wilder RSI, eleven candle labels, strict pivots, horizontal levels, two-point lines and fixed-duration aggregation. All additions below are research candidates. Parameters are reproducible starting points. Freeze each study before scoring it.

## Evidence and priorities

[Lo, Mamaysky and Wang](https://www.nber.org/papers/w7613) found conditional return differences for some algorithmic patterns in historical US equities. [Marshall, Young and Rose](https://www.sciencedirect.com/science/article/pii/S0378426605002116) found no value for their candlestick rules on DJIA stocks. Treat each shape as an event whose incremental information must be measured.

[Time series momentum](https://www.aqr.com/insights/research/journal-article/time-series-momentum) motivates a trend baseline across diversified futures and forwards. Its evidence does not establish an intraday edge in spot crypto or equities. [Bajgrowicz and Scaillet](https://www.sciencedirect.com/science/article/pii/S0304405X1200116X) motivate recording failed alternatives and testing persistence after costs.

Build in dependency order. Prefer features that answer different questions. A rising EMA, positive MACD and positive trailing return all reuse the same price history.

## 1. Measurements

At closed bar t, C, H, L and V denote close, high, low and volume. A prior window ends at t−1. Use prior thresholds to classify the current bar. Return unavailable during warm-up, on missing required inputs or for undefined ratios. Preserve a measured zero.

| Component | Initial specification | Interpretation and limitation |
| --- | --- | --- |
| [True range](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/true-range), ATR and ATR% | Maximum of H−L, abs(H−previous C), abs(L−previous C). Seed with 14 valid ranges, then smooth with weight 1/14. ATR% = 100 ATR/C. | Scale distances across assets and detect unusually large moves. No direction. Exclude mechanical split gaps. |
| [Donchian channel](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/price-channels) | Highest high and lowest low over 20 prior bars. Also expose midpoint, width and relative close location. | A close above the high sets a new closing breakout. Including the current high would make this impossible. |
| Return and efficiency | C/C[n bars ago]−1 and absolute n-bar price change divided by sum of absolute one-bar changes over n=20. | Direction and path straightness. High efficiency can describe a decline. A single jump can dominate. |
| Bollinger bands and [BandWidth](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/bollinger-bandwidth) | SMA20 ± 2 population standard deviations. Width = band span / SMA. %B = (C−lower)/span. Compare width with its prior 120 values. | Compression describes low relative dispersion. A close outside a band can persist in a trend. |
| [DMI and ADX](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/average-directional-index-adx) | Keep the larger positive high advance or low decline, zero both on ties. Divide Wilder-smoothed moves by smoothed TR and scale by 100. For P = +DI and M = −DI, smooth DX = 100 abs(P−M)/(P+M) over 14 valid values. | DI ordering gives direction. ADX describes strength with lag. Compare with simpler efficiency before combining. |
| [MACD](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/macd-moving-average-convergence-divergence-oscillator) and PPO | EMA12−EMA26, EMA9 of that spread and their difference. PPO scales the spread by 100/EMA26 before signal smoothing. | A rising negative histogram means the spread is catching up to its signal. It can remain negative. Compare against EMA alone. |
| [Session VWAP](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/volume-weighted-average-price-vwap) | Cumulative sum of V(H+L+C)/3 divided by cumulative V. Reset at the specified session open. | Bar approximation to traded VWAP. Use distance in prior ATR units. Price above VWAP alone says nothing about the next return. |
| [Relative volume by time](https://www.tradingview.com/support/solutions/43000705489-relative-volume-at-time/) | Divide current completed volume by median volume at the same session offset over 20 previous comparable sessions. | Participation relative to the usual time of day. Preserve feed identity. Large volume alone cannot distinguish buying from selling. |

Build ATR, prior channels and crossing events first. Add efficiency and bands for context, then test DMI and MACD as alternative features. Gate volume features on coverage. Use exchange calendars for equities and a declared UTC boundary for continuous venues. Reject missing slots, incompatible feeds and synthetic index volume. Defer order imbalance, volume profiles at exact prices and trade aggressor classification until suitable trades or quotes exist.

## 2. Events and patterns

Use a frozen reference level R known before the first test bar and a tolerance b = 0.1 × prior ATR14, frozen with R. Distances are illustrative. Mirror high and low rules for bearish events. Preserve the active side, anchor identity and confirmation time.

| Event | Observable definition | What to investigate |
| --- | --- | --- |
| Cross and recovery | Cross up when previous difference ≤ 0 and current difference > 0. Reverse inequalities for down. Require both readings. | Separate entering a state from staying there. RSI crossing back above 30 tests recovery after weakness. |
| Breakout | First close above R+b after a close at or below that threshold. Record wick-only excursions separately. | Does a confirmed break persist beyond the next open? |
| Retest | Within ten subsequent bars, range intersects [R−b,R+b] and close returns above R+b. Cancel on a close below R−b or expiry. | Compare waiting for acceptance with immediate entry. Count missed breakouts. |
| Failed breakout | Following a confirmed upside break, close below R−b within five bars. A wick above R+b closing below R−b on the initial bar is a separate rejection. | Test reversal or avoidance. OHLC cannot identify stop orders or manipulation. |
| Compression and release | Width below its prior tenth percentile for three consecutive bars. Arm for five bars, freeze the range and record the first close outside it. | Estimate absolute movement separately from signed return. A volatility forecast may have no directional edge. |
| Swing structure | Compare the last two confirmed highs and last two confirmed lows. Both higher imply rising structure, both lower imply falling, otherwise mixed. | A close through the last opposite swing flags possible change. Wait for a new confirmed pair before declaring reversal. |
| Regular RSI divergence | Two confirmed lows 5–50 bars apart, second price lower by more than b and second RSI higher. Sample RSI at each pivot bar. Publish at the second confirmation. | Weakening downside momentum. Compare with lower lows without divergence. Hidden bullish divergence reverses both comparisons and needs a rising context. |
| Double bottom or top | Two confirmed lows within b, 5–50 bars apart, with an intervening confirmed high at least one prior ATR above both. Freeze that high as neckline. Require a later close above neckline+b within 20 bars. | Separate an unconfirmed candidate from a completed reversal. Cancel below the lower low minus b. |
| Trend line retest | Freeze the last two confirmed same-side pivots. Count a later third contact within b followed by a close on the original side. | Two points always define a line. Test whether a third interaction adds information. Never refit old signals. |
| Harami and rejection | Opposite nonzero body strictly inside the prior body, or an existing hammer shape near frozen support after a negative five-bar return. | Compare body containment with full-range inside bars. Compare support alone with support plus shape. |
| Morning or evening star | First bearish body ≥ prior ATR, second body ≤ one third of the first, third bullish close above the first body midpoint. Mirror for evening. | Keep session-gap and continuous variants separate. Publish only after bar three. |
| Opening range and overnight gap | Freeze high and low of the first 30 complete regular-session minutes. Measure opening gap from prior adjusted session close in prior daily ATR units. | Test continuation versus gap fill independently. Skip incomplete sessions and unresolved corporate actions. |

Defer head-and-shoulders, wedges, flags and harmonic ratios until simpler swing baselines survive. Each extra tolerance, pivot choice and expiry adds a trial. A visual fit alone cannot define a reproducible detector.

## 3. Strategy hypotheses

The current replay holds a single long or flat position. A bearish observation may close or veto a long. Short selling would require separate execution and financing contracts. Evaluate decisions at completed closes, execute at the next eligible open and ignore repeat entries while invested. Use one fixed notional convention per comparison. Each row is a proposed experiment.

| Study | Entry while flat | Exit at first matching close | Control |
| --- | --- | --- | --- |
| Trend continuation | Daily close breaks the prior 20-bar high | Close below prior 10-bar low | Buy and hold, then compare adding the ATR buffer |
| Pullback in trend | Last complete 4h close above a rising EMA50, 1h RSI14 recovers above 40 | 4h close below EMA50 or 12 hourly bars held | Same recovery without higher-frame filter |
| Range reversion | Prior 20-bar efficiency below 0.25, close crosses back inside lower Bollinger band | Close reaches SMA20 or ten bars held | Re-entry without efficiency filter |
| Volatility release | First upside release after compression | Close below frozen range midpoint or ten bars held | Same range break without prior compression |
| Failed downside break | Recover above frozen support plus b within five bars of a downside break | Close below support minus b or five bars held | Immediate support rejection |
| Intraday participation | First close above completed opening range with relative volume above 1.5 | Close below session VWAP or scheduled pre-close exit | Same breakout without volume filter |

For intraday tests, schedule the last exit decision early enough to fill inside the same session. Skip entries without a later eligible exit. Compare opportunity count, market exposure and net return on the same dates. Never restrict a breakout baseline to events known later to retest.

## 4. Integration and acceptance

1. **Keep measurements independent.** Extend the versioned engine readings with optional outputs and explicit readiness. Use bounded rolling state per instrument, timeframe and parameter set. Compute shared inputs once. Strategies consume events separately from position sizing and execution.
2. **Preserve event history.** Capture levels and lines before the structure update removes broken references. For example, with resistance 100 and b=0.2, a close at 100.4 confirms the break. A subsequent low of 100.1 and close at 100.5 confirms a retest even if the original resistance has disappeared. Emit once per anchor and event type. Store occurrence, availability, expiry, reason, direction and immutable reference values. Expire pending patterns across gaps or unadjusted splits.
3. **Test time boundaries.** Include exact threshold equality, ties, zero range, zero volume, incomplete frames, simultaneous timeframe closes, late data and future mutations. Version 1 accepts a flat bar as a doji. Flag flat bars separately and exclude them from shape studies. A pivot with two right bars becomes available two closes later. Never move a divergence back to the pivot. Use the latest availability of all inputs.
4. **Build an event study before optimizing.** On development data, predeclare a primary horizon and secondary horizons such as 1, 5 and 20 bars. For a signal at close t, measure from open t+1 to open t+1+h. Report eligible and censored counts, median and mean returns, hit rate, adverse and favorable excursions during the holding window and round-trip costs. Never count the exit bar's later high or low. Distinguish gross excursions from executable P&L.
5. **Compare like with like.** Use the same instrument, time of day, horizon and prior regime for control events. Provide a non-overlapping sample and account for dependence across events and assets. Purge training labels reaching validation. Fit thresholds only on prior data. A change in the distribution of absolute returns warrants a volatility study before any directional claim.
6. **Evaluate the portfolio separately.** Register each Python strategy and parameter schema through the shared CLI and API before exposing it in the UI. Compare net excess return, drawdown, turnover, exposure, fills and break-even round-trip cost. Stress costs and one extra bar of delay. Remove each filter in turn and check stability across instruments and windows.
7. **Record every search.** Count discarded timeframes, horizons, filters and parameter variants. Use the [existing walk-forward diagnostics](../runbooks/local-development.md) on paired portfolio folds, never on individual overlapping events. Twelve paired folds are a software minimum. Sample adequacy depends on dependence and uncertainty. Reserve independent final evaluation for a frozen candidate.

The first delivery should demonstrate a complete path from a prior channel and ATR to a single breakout, retest or failure event, then a reproducible event study. Require an unchanged prefix under future-data mutation, identical streaming and historical events, and bounded memory on long inputs before adding more detectors.

## Follow-up priorities after the first screen

- **Price move conditional on volume.** First compare existing `channel_down` and `high_volume` together. Then test a negative close-to-close return larger than one prior ATR conditional on same-slot participation. Separate ordinary, high and missing volume. [Campbell, Grossman and Wang](https://www.nber.org/papers/w4193) link volume and return autocorrelation in equities. Intraday event thresholds are a new hypothesis.
- **Distance from a yearly high.** For equities, calculate close divided by the maximum of the prior 252 session closes on a consistent split basis. Contrast entry into the top 5% band with shorter 20-day extremes. [George and Hwang](https://onlinelibrary.wiley.com/doi/full/10.1111/j.1540-6261.2004.00695.x) study a cross-sectional effect. Single-instrument results need a separate test. Extend the embargo, warm-up, corporate action handling and block sizes before adding this feature.
- **Opening versus closing momentum.** For a liquid US index ETF, measure the return from the previous close through the first 30 minutes. Test the final half-hour separately, including a feasible order time and close model. [Gao et al.](https://www.sciencedirect.com/science/article/pii/S0304405X18301351) provide the research premise. Generic forward bar counts do not replicate that design.
- **Before broad searches**, prioritize a hard development discovery/replication split, per-feed eligibility checks, power and coverage previews, block sensitivity and a cumulative trial ledger across branches. Inspect rejected cases and benchmark the null false-positive rate on synthetic paths with volatility clustering. Use realistic trade-level costs and delayed fills before interpreting any shortlist economically.
