# Operations deployment

The **Operations images** workflow builds two images for the independent qtrade-engine project. Select the web and Python image digests from the same release. Keep operations data and secret files outside the checkout.

## Staging and portal link

1. Create a dedicated staging ingress network and use a staging project name. Set `QTRADE_OPS_WEB_IMAGE` and `QTRADE_OPS_PY_IMAGE` to complete image digest references. Set `QTRADE_INGRESS_NETWORK` to the prepared external network and `QTRADE_OPS_PROJECT` to the isolated project.
2. Supply `QTRADE_OPS_AUTH_FILE` and `QTRADE_PAPER_CONFIG_FILE` as absolute paths. Bind-mounted files must be readable by the container's UID 10001. Use private host ownership and appropriate permissions. Authorization accepts an `access` object with issuer, audience and a `subjects` map from Access subject to `operator` or `auditor`. Local testing can use `bearer`, a map from actor to an object with role and SHA-256 hash of a random token. The raw token never belongs in Git or an environment file. [Cloudflare Access assertion validation](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/).
3. Configure the paper instrument, threshold, order quantity, initial cash, maximum notional, maximum loss and costs. The [synthetic fixture](../../tests/fixtures/paper-operations-config.json) shows the shape. A new paper account starts paused. Changing configuration requires a fresh account volume or an explicit migration of the saved state.
4. Run `make ops-config`, then `make ops-up`. Verify the runner heartbeat, market observation and last successful reconciliation in the panel. Inspect `make ops-logs` for startup failures. Confirm the auditor can read state and reports while the API rejects mutations for that role.
5. Attach the staging connector to the ingress network and route its HTTPS origin to `http://qtrade-ops-web:8080`. Apply Access policy to the origin. Configure one link in the host portal to the staging hostname. The browser opens the panel at that hostname and invokes the API on the same origin.

Verify the connector resolves the web service after changing its container IP. Record the host portal version and container IDs before the test. Deploy a second pair of image digests, verify the same portal link and persisted state, and roll back to the previous pair. Compare the host portal evidence afterwards.

## Backup and rollback

Pause the bot and confirm acknowledgement before a planned change. Stop the project before copying the two SQLite databases and their WAL sidecars as a set. Use the database files and private configuration from the same snapshot. Keep the backup outside the volume and verify it by restoring it into a separate Compose project. Reconciliation must complete before resuming exposure.

For a release rollback, restore the prior image digests first when the on-disk contracts are compatible. Run `make ops-config` and `make ops-up`, check the version, heartbeat and reconciliation, and leave the bot paused until the operator confirms the result. If storage contracts differ, use the compatible backup and document the cutover.

## What the verification proves

Synthetic local CI checks replay parity, timeouts after order acceptance, stale feeds, gap recovery, audit authorization and command idempotency. Local Compose can exercise the actual gateway and runner on an isolated ingress network. VPS network reachability, Access membership and the live portal link must be checked on the authorized staging deployment. [Paper runtime architecture](../adr/0009-supervised-paper-runtime.md).

## Read-only audit and commands

The browser uses `/api/ops/v1/` on the panel origin. An auditor can read `state`, `journal`, `commands/{id}` and `fills.csv`. Journal queries accept `order`, `after`, `limit`, `reference`, `kind`, `since` and `until`. The default `order=asc` returns increasing journal IDs. Use `order=desc` for the latest entries. Pass the previous page’s `next_cursor` as `after` with unchanged filters and order. The cursor is exclusive in either direction. Timestamp bounds use explicit offsets and the end is exclusive. Follow an order ID from its signal and intent to its fill or rejection. Filter `order_unknown` to locate a missing acknowledgement, then check later entries for the same reference.

An operator submits JSON to `commands` with an opaque 64-character lowercase hexadecimal `id` and one of `pause`, `resume`, `cancel_pending` or `close_position`. Retry a lost HTTP response with the same ID and action. Poll the command resource for confirmation and keep commands separate. The fills CSV includes only paper executions.

## Reproduce a local staging check

Run `make stage` with a local Docker socket. It builds two releases, starts the web gateway and authorized API, and uses a separate connector on an isolated ingress network. A synthetic runner process exits after the private ledger accepts a fill and before the operational journal acknowledges it. The next process reconciles the same order. The check compares the signal, intent, fill, balance and CSV, verifies stale-feed behavior, swaps both image tags behind the same URL, rolls back and restores both databases into fresh volumes.

Run `make stage LIVE=1` to start the standard runner against Kraken's public feed, disconnect its network and confirm recovery. The live check keeps the disposable account paused. It needs public feed availability and is separate from deterministic CI.

For an interactive staging check, follow the steps below.

Build the two Dockerfiles locally and create a dedicated bridge network for the test ingress. Use a unique local Compose project. Supply local tags, a temporary authorization file and the synthetic bot configuration through the variables above, then start `docker compose -p qtrade-paper-check -f infra/compose/compose.ops.yaml up -d --wait` directly. Immutable-image validation still applies to a deployment through `make ops-up`.

From an independent test connector on the ingress network, follow the same link to the web gateway throughout each release. Exercise both roles, a public closed candle, duplicate observations, the journal and CSV, and the separate paper controls. Disconnect the runner's feed network and reconnect it without stopping the API. Confirm the stale state and later reconciliation. For a restore rehearsal, stop the local project, copy both volumes into a disposable project and verify ledger integrity and reconciliation there. Remove the test project and network after checking the rollback.
