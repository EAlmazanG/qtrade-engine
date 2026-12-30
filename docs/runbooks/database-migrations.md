# Persistence and migrations

## Local research

Use `make migrate` from the repository root to upgrade the local SQLite database. Set `DATABASE_URL` to select the target file. Back up the database before applying a migration, and stop the local API and worker before copying or restoring the database and its sibling `*.market` directory. Both belong to the same backup.

Revision `20261219_06` creates `research_run_summaries` and reads each completed report once to populate it. Allow time for this step on large libraries. It preserves the original reports. Downgrading this revision drops only the derived table. Upgrade the worker and API together.

The snapshot migration preserves established dataset IDs, reports and queued jobs. Existing payloads remain readable through the legacy adapter until they are backfilled. After migrating the schema, convert the old payloads with both services stopped:

```sh
make backfill
```

For Compose, stop the research API and worker, then run:

```sh
docker compose -f infra/compose/compose.research.yaml run --rm --no-deps research-api \
  /opt/venv/bin/alembic -c /opt/qtrade-api/alembic.ini upgrade head
docker compose -f infra/compose/compose.research.yaml run --rm --no-deps research-api \
  /opt/venv/bin/python -m app.modules.datasets.backfill
```

For each dataset, the command verifies and archives the source, writes and validates the Parquet snapshot, and commits the manifest before dropping that row's embedded payload. Retry an interrupted backfill with the same command. The application checks the Parquet checksum before replaying a snapshot. Restore a matching database and market directory if either is lost. A SQLite `VACUUM` after successful backfill can reclaim freed pages. Schedule it with the services stopped and enough disk space for a second copy. To roll back to an application that expects embedded payloads, restore the pre-upgrade backup.

The Kraken catalogue can record a saved response from the [public AssetPairs endpoint](https://docs.kraken.com/api-reference/market-data/get-tradable-asset-pairs). Record the UTC observation timestamp when obtaining the response, and retain the input in the private data directory. From `apps/research-api`, point `DATABASE_URL` at the migrated research database and run:

```sh
PYTHONPATH=../../packages/adapters:../../packages/engine uv run --locked \
  python -m app.modules.datasets.catalog BTC/EUR 2026-01-01T00:00:00Z /path/to/asset-pairs.json
```

## Paper operations

Back up the operations SQLite file and the runner's private paper ledger with both writer services stopped. Startup projects the existing filled journal events into `executions`. Subsequent events and their executions commit or roll back together. The established CSV route reads this table in journal order. Reconcile journal, fills and balances after restoring, before resuming bot decisions. See the [deployment runbook](docker-deployment.md).

## Local pattern studies

Revision `20261220_07` adds the isolated study queue and report table. No existing records change. Downgrade drops pattern reports. Export them first.

## Research fee profiles

Revision `20261222_08` adds `research_fee_profiles` and seeds the published fee schedules. Opening the updated workspace imports previous browser profiles for all markets from that browser origin. Repeat for each browser or origin used previously. Equal profiles deduplicate. Different values with the same name receive a digest suffix. Browser keys are removed only after all corresponding saves succeed. If migration fails, retain the original browser data and reload after restoring local API access. Back up the database before downgrade, which drops the entire profile table. Existing job snapshots remain independent.

Revision `20261224_09` creates `research_pattern_plans` and `research_pattern_attempts`. Existing jobs and reports retain their original identities and manual counts. Back up the database before upgrading. Downgrading drops the ledger and its attempt counts. Restore the matching backup to recover plan membership.

## Job recovery

Revision `20261225_10` adds a worker generation and an empty retry history to existing runs, experiments and pattern jobs. Stop the worker and API, back up the database and market directory together, and upgrade both services together. Existing reports retain their IDs. Downgrading removes retry history and generation counters.

Revision `20261226_11` adds `research_fee_origins` for distinct profile selections alongside each normalized job. Existing jobs and reports are unchanged. No historical profile names are inferred. Downgrading drops this attribution history, including records for deleted profiles. Back up the database and market directory before upgrading both services.

Revision `20261227_12` adds nullable study progress and failure codes. Earlier jobs have neither field populated. Use the same backup and coordinated upgrade procedure. Downgrading discards these two fields.
