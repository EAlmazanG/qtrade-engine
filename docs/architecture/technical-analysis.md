# Technical analysis toolkit

Version 1 consumes closed `Candle` events and emits observations. Keep one instance per instrument and replay window. Supply warm-up bars before scoring. Record the version, periods, pivot settings, durations, anchor and input identity with the experiment.

## Combine timeframes

```python
from datetime import timedelta

from qtrade_engine.structure import MarketStructure
from qtrade_engine.technicals import MultiTimeframe, Technicals

minute = timedelta(minutes=1)
hour = timedelta(hours=1)
frames = MultiTimeframe(minute, {
    minute: lambda: Technicals(ema=(9, 21), rsi=(14,)),
    minute * 5: lambda: Technicals(structure=MarketStructure(left=3, right=2)),
    hour: lambda: Technicals(sma=(20, 50), patterns=False),
})

for updates in frames.stream(closed_bars):
    current = updates[minute]
    hourly = frames.latest(hour)
    if current.patterns and hourly is not None:
        print(current.available_at, current.patterns, current.rsi[14],
              hourly.available_at, hourly.sma[20])
```

Each factory must build fresh tools, including nested detectors. `update` returns only newly closed frames. Use `latest` for context. Reusing the latest hourly pattern as a new event every minute would count it repeatedly. `available_at` assumes delivery at the close. A delayed feed must also enforce its actual receipt time.

Fixed UTC durations must be multiples of the base. Buckets start at the Unix epoch or the configured anchor. Incomplete edges are discarded. A gap resets every frame, including warm-up and cached readings. Duplicate and overlapping inputs fail. For exchange sessions, feed calendar-validated native candles to one `Technicals.update` per duration and synchronize by availability. Fixed UTC buckets do not model exchange holidays or daylight saving transitions. Reset before unadjusted splits and warm up again.

## Definitions

- SMA uses the last N closes. EMA starts with their arithmetic mean and then weights each new close by 2/(N+1). Wilder RSI starts with N changes and uses weight 1/N. A flat series gives 50. Missing warm-up values are `None`.
- `CandlePatterns` may emit multiple shape labels. A doji has a body at most 10% of the range. A hammer or inverted hammer has a dominant wick at least twice the body and the opposite wick at most half the body. A marubozu requires a body of at least 90%. Doji takes precedence.
- Inside and outside bars compare strict high and low bounds. Engulfing requires a larger opposite body enclosing the previous body. Three soldiers or crows require three same-direction bodies, progressive closes and each subsequent open inside the previous body, including boundaries. Labels imply no prior trend or forecast.
- `MarketStructure` emits strict local highs and lows once. Tied extremes are ignored. A pivot occurs at the candidate close and becomes available only after the configured right-hand bars close. Consume `confirmed` at confirmation time.
- Two or more same-side unbroken pivots within the configured basis points of a new pivot form a horizontal level at their mean. Touches count pivots at formation. Each side retains up to 32 candidate pivots and 32 levels by default.
- A trend line joins the two latest confirmed highs or lows. Its slope is price per observed bar. Use `line.price_at(structure.index)` on the current reading. Lines and levels expire on a close strictly through them. These are geometric references without an estimated probability of reversal.

## Research extensions

See the [technical pattern research plan](../product/technical-research.md) for proposed detectors, interpretation, study controls and acceptance tests.

The [pattern laboratory](../runbooks/pattern-lab.md) combines the detectors in PatternScanner and exposes matched event studies.
