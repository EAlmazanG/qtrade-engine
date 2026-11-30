# Research API

Own local research routes, case orchestration and SQLite metadata. Keep routers thin, use typed validation at the boundary and share use cases with the CLI. Place reusable strategy and execution semantics in the engine. Run heavy work outside HTTP request handlers and give each job a stable identifier.

For API or persistence changes, check client compatibility, cancellation or retry behavior when applicable, and migration impact on existing data. Apply `make migrate` against a disposable local database when testing a schema change. See [backend architecture](../../docs/architecture/backend.md) and [migrations](../../docs/runbooks/database-migrations.md).

Checks: `make lint typecheck SCOPE=python` and `make test SCOPE=api`. Format touched files or use `make format SCOPE=python` and review the resulting diff.
