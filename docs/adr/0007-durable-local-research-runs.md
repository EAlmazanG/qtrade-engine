# ADR 0007 · Durable local research runs

## Decision

Store the dataset, validated parameters, manifest, state and final report in the existing local SQLite volume. The run identifier comes from the same manifest function as the CLI. A unique primary key deduplicates concurrent submissions. The worker compares the computed output against the stored identifier and manifest before publishing it.

Use one separate worker process with no network. It holds an OS file lock beside the SQLite database for its lifetime, claims one queued row in a short transaction, and runs the CPU work after releasing the transaction. It commits the report and completed state together. A process crash releases the lock. The next owner requeues interrupted rows before polling. This recovery is safe because runs use immutable input and have no side effects beyond persisting their report.

Expose only research routes through a same-origin web proxy with a fixed upstream. Keep the web out of the database volume. The browser keeps the run ID in its URL and reads persisted results. Validated parameter strings and canonical JSON retain decimal precision at the API boundary.

## Trade-offs

The single worker and file lock target a local filesystem and one Compose project. Keep the database and lock on the same local volume. Parallel workers or network filesystems require a different claim and recovery strategy. The API and worker must use the same release. When a strategy or model version has changed between submission and execution, the worker records a typed identity failure.

The API and web expose registered inputs only. Keep holdout datasets outside the research volume and the accessible inputs until there is a separate evaluation workflow.
