# Bot runner

This directory specifies the first implementation. Start with one effective writer per account. Restore strategy state and reconcile platform orders, executions, balances and positions before allowing new exposure. Persist intent before submission and resolve uncertain outcomes with the venue before retrying.

Pausing blocks new decisions and keeps reconciliation running. Keep cancellation and position closure explicit. Preserve limits and protection orders during rollback or downtime according to the documented policy. Keep broker credentials and execution dependencies in this runtime and use approved fixtures or paper environments for development.

Use `make engine-test` for shared reference behavior and the [failure scenarios](../../docs/runbooks/testing.md) when introducing or changing the runner.
