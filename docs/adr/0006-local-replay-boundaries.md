# ADR 0006 · Local replay boundaries

## Status

Accepted for the first research iteration.

## Decision

Keep the engine deterministic and independent of provider formats, the filesystem, HTTP and persistence. Define strategy behavior over normalized candles and keep accounting in the replay. Use a thin Kraken adapter for file formats and a research use case for parameters, manifests and reports. The CLI calls that use case directly. The local API can call it from a worker in the next iteration.

Use a small event loop as the reference implementation. Its fixed-fee behavior agrees with the existing oracle. The fee, spread and slippage fixture balances against a manual ledger and an isolated Backtrader 1.9.78.123 run, which matched both fill prices, commissions and final cash. Keep these reference semantics when evaluating a different simulator or a faster execution path. Adoption requires agreement on the same cases and a material improvement in fidelity, runtime or maintenance. [Backtrader order execution](https://www.backtrader.com/docu/order-creation-execution/order-creation-execution/) · [Backtrader slippage](https://www.backtrader.com/docu/slippage/slippage/).

US equity replay also accepts a versioned per-share commission model with an order minimum and a cap based on the executed notional. Apply the floor before the cap and use the quantity actually executed after any corporate actions. Freeze the cost model version and configuration with the candidate. Cost stress multiplies the fee schedule and execution frictions together.

An assessed cost schedule adds configurable sell-side charges separately from the broker commission. Apply the notional charge and cap the separate per-share charge before debiting the net ledger. The gross ledger continues to use unadjusted fill prices. Replay scenarios declare the applicable rates explicitly.

## Consequences

The model assumes a continuous hourly spot market, candle availability at close, and fills at the following candle open adjusted for costs. At an identical timestamp, the prior close precedes the next open. This priority is part of the simulation model. Recorded feed delays and finer execution data are needed to test whether a live fill at that price would be possible. Missing intervals fail validation and remain visible.

Keep the research stack local and preserve the existing deployment boundary. The [iteration plan](../product/research-iteration.md) records dataset verification and the next delivery gates. The [local runbook](../runbooks/local-development.md) defines executable examples and report semantics.
