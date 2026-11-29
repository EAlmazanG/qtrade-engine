# Python engine

Keep the engine independent of network, UI and storage. Use an injected or controlled clock, causal inputs and decimal arithmetic for execution accounting. Version output schema, costs and strategy behavior. Keep trial selection outside the final sample.

Test time or accounting changes with a hand-checked fixture. Include determinism, values at the decision boundary and a future-data mutation where relevant. Run `make engine-test api-lint api-typecheck`. Use `make reference` to inspect the current JSON contract. See [engine architecture](../../docs/architecture/qtrade-engine.md).
