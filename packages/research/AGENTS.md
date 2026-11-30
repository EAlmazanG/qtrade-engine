# Local research workflows

Own input validation, run manifests, reports, and the research CLI. Keep provider formats in adapters and simulation semantics in the engine. Put use cases behind transport-independent functions so the local API can reuse them.

Verify machine-readable output, invalid input, and deterministic identifiers with `make test SCOPE=core` and `make lint typecheck SCOPE=python`. Keep real datasets and reports under the ignored local data directory.
