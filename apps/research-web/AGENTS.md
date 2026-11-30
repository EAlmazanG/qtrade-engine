# Research web

Own the loopback-only research UI. Prefer server components and use client components where interaction needs them. Render typed strategy parameters from the shared schema and show backend validation errors at the relevant fields. Keep public browser config free of secrets.

For jobs and results, show loading, empty, failed and cancelled states when relevant. Preserve run identifiers and units in comparisons. Test the behavior through visible controls and keyboard navigation when altering interactive UI.

Checks: `make lint typecheck test SCOPE=web`. Format touched files or use `make format SCOPE=web` and review the resulting diff. See [frontend architecture](../../docs/architecture/frontend.md).
