# Data and broker adapters

Verify the provider before implementation. Keep history, streaming and order execution as separate capabilities. Normalize instrument identity, event and availability times, precision and order states at the boundary. Reject configurations that exceed the declared capabilities.

Keep fixtures for gaps, duplicates, revisions, reconnects and historical/live mismatches. Execution fixtures cover ambiguous outcomes, reordering, partial fills and incomplete history. Run the same contract suite against each connector once introduced. Use `make test SCOPE=core` for shared engine behavior and the [adapter verification cases](../../docs/runbooks/testing.md) for new contracts.
