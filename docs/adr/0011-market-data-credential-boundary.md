# ADR 0011. Local market-data credential boundary

## Decision

Use an operator-launched, pinned local research image to query market-data providers. On macOS, the launcher reads provider-specific Keychain items and streams a bounded credential bundle through standard input. The image sends only the appropriate credential to each provider. The collector relies on fixed provider endpoints, direct TLS connections and explicit validation of the requested operation. The research worker continues to run offline.

Use Alpaca Paper Only credentials and a separate Massive Basic key when needed. A Paper Only key can submit simulated orders to Alpaca, so treat it as a credential with paper trading permissions. The reviewed collector exposes historical bars, the market calendar and IEX streaming. It has no order submission feature.

The operator keeps a reviewed launcher copy beyond the agent's writable workspace and specifies a reviewed local image by its immutable image ID. The container runs with a read-only root filesystem, a private output mount and no published ports or Docker socket. It receives credentials only on standard input. The agent works with provider aliases, snapshots and results.

## Trust assumptions

The host account, operating system, Keychain access controls and Docker daemon are trusted. A process sharing the operator's privileges or holding Docker access can undermine these controls. Keep the acquisition session and Docker access with the operator. Run agent automation under an identity without access to the operator's Keychain, Docker socket or launcher installation. Use a provider account with the least available privileges. Real broker credentials and deployment remain separate.

The shell integration reads Keychain values only for the current capture. It does not persist them in the project or Docker configuration. Existing environment-variable access remains available for SDK-compatible local development. Use the Keychain launcher for account credentials. Rotation takes effect on the next launch. Cancel long captures before rotation if required and revoke old keys at the provider.

## Local browser entry

The loopback-only workspace also accepts session credentials for completed-session downloads. A separate capture service receives and retains the credentials in memory, and exposes only status, removal and evidence operations through a same-origin proxy. Its evidence volume is separate from the replay input volume. Startup and service restart begin with empty credential state. Browser-based entry assumes trusted local users and workspace code. Use the reviewed Keychain launcher for the isolated operator workflow.

See the [local launch and rotation runbook](../runbooks/market-data-credentials.md).
