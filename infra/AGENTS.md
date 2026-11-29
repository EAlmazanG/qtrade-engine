# Runtime and deployment

Keep research bound to loopback and operations in its own Compose project. Use image digests, per-service secrets and environment-specific networks. Validate configuration locally before changing real systems. Keep credentials and connection details out of logs and review artifacts.

Run `make compose-check` for Compose or network changes. Verify affected images with the relevant GitHub CI job or an isolated local container. Follow the [deployment runbook](../docs/runbooks/docker-deployment.md) for authorized staging or production changes and capture the evidence for rollback.
