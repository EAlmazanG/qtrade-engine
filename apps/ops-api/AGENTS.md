# Operations API

Serve paper state, version, ledger and logs behind the operations gateway. Scope the audit identity to read-only queries with pagination and redaction. Authorize mutations before persisting them. Surface command receipt, application and rejection as distinct states, linked to actor and command ID. Credentials for broker execution belong to the runner.

For each new command include checks for authorization, idempotent retry and audit evidence. Run `make test SCOPE=core` and `make lint typecheck SCOPE=python` and consult the [operations verification cases](../../docs/runbooks/testing.md).
