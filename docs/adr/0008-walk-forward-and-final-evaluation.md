# ADR 0008 · Walk-forward and final evaluation

## Decision

Run experiments on registered development data using the reference engine. Use rolling training windows followed by a declared gap and non-overlapping validation windows. The window receives only past warm-up candles. Each scored window starts with the configured cash and a flat position. Warm-up emits no orders, and pending signals at the last close expire at the window boundary. Open positions are marked at the last close. The resulting compounded fold returns describe a sequence of reset simulations.

Before execution, validate a bounded threshold grid, risk constraints, cost scenarios and limits on replays and aggregate bars. Rank training trials by net return, then lower drawdown, then ascending threshold. Retain attempted trials, including rejections and simulation failures. Run the selected threshold and a fixed-size buy-and-hold benchmark on the same validation candles, with identical starting capital, fees and next-open semantics. Each stress scenario multiplies commission, minimum fee, spread and slippage for both. The benchmark attempts to enter at the first eligible open and stays invested. A rejected entry makes the benchmark ineligible for proposal qualification.

A proposal uses the last training-selected threshold when every validation fold passes its stated fill and drawdown constraints without rejected orders and remains profitable under the declared stresses. The base compounded return must exceed the benchmark. This validates a rolling selection procedure. Treat the last threshold as a candidate for separate confirmation. Hourly volatility uses sample standard deviation of close-to-close equity returns, starting from cash. Sharpe is unannualized with a zero risk-free rate and is unavailable at zero volatility or when returns cannot be computed. Drawdown duration is measured in underwater closes. Exposure is the fraction of scored closes with a position and turnover is traded notional divided by starting cash.

## Runtime

Use the existing offline worker and SQLite to store reports, attempts, and progress. A requeued experiment starts again from its deterministic identity. Cancellation stops after the current replay and preserves status and progress. Completed reports retain every trial outcome. The replay budget bounds worst-case work before enqueueing. Keep the engine serial until profiling supports a change and comparison against the fixed reference cases passes.

Freeze a qualified candidate with its source report digest, versions, constraints and stress scenarios. Run the final evaluation as an operator-controlled one-off container. Mount just the candidate, final dataset and an operator-owned receipt directory. The application, worker and research agent must have no mount or credentials for that material. The receipt ledger rejects overlapping final intervals per instrument and returns the same recorded report for an exact retry. A failed qualification consumes the interval. Reuse the same operator ledger across evaluations. The receipt records results even when the candidate is rejected.

The candidate and receipt hashes provide reproducibility and tamper detection. The operator controls trust in the source report and the account or sandbox that owns the receipt directory. A host-native agent with the operator's filesystem privileges needs a separate sandbox or user account before it can be trusted with experiments.

See the [local runbook](../runbooks/local-development.md) for commands and [the iteration summary](../product/research-iteration.md) for validation.
