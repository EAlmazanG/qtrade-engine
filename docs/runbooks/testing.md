# Pruebas y criterios de avance

`make ci` valida documentación, Compose, lint, tipos y suites de investigación y replay. GitHub CI también audita dependencias runtime y valida la imagen operativa. `make engine-test` comprueba el saldo calculado a mano, la repetibilidad, el orden temporal y la ausencia de influencia de velas posteriores sobre las primeras ejecuciones. `make reference` emite el caso en JSON.

`make research-backtest` runs the hourly fixture through the research CLI. The [local development runbook](local-development.md) documents the same path for a saved market data snapshot.

## Investigación y optimización

Cada conector necesita casos para datos faltantes, duplicados, diferencias entre histórico y directo y capacidad incompatible. Cada modelo de ejecución necesita reglas para huecos de precio, comisiones, redondeo, disponibilidad y órdenes ambiguas dentro de la vela.

Antes de ampliar el simulador, ejecutar el mismo fixture con una implementación mínima y un motor existente. Medir exactitud del libro, soporte de datos, dependencias, recursos y esfuerzo de mantenimiento. El benchmark local fija dataset, máquina, número de ensayos y condiciones de caché.

Los lotes necesitan pruebas de validación común entre API y CLI, conservación de fallos, ajuste de transformaciones por ventana y separación efectiva de la muestra final en todos los procesos de búsqueda.

## Operaciones

Probar en orden replay, shadow con datos en directo, paper y sandbox del proveedor cuando exista. Comparar replay y paper con el mismo estado inicial, versión, reloj, eventos de mercado y eventos de ejecución.

Antes de habilitar órdenes reales, simular timeout tras aceptación, ejecución parcial durante cancelación, mensajes fuera de orden, pérdida de VPS y dos runners concurrentes. Verificar un único escritor por cuenta, deduplicación, límites y reconciliación de saldo y posiciones. Contrastar el diario y las exportaciones con extractos representativos, incluidas comisiones en distintas monedas y actividad externa cuando aplique.


Walk-forward fixtures cover bounded work, causal training windows, deterministic ranking, rejected and failed trials, benchmark and stress outcomes, queue recovery and cancellation, and final-period reuse. Run `make engine-test api-test web-test`. The optional operator Docker check exercises an isolated evaluator with only synthetic inputs and a disposable receipt ledger.


Paper operations tests run with `make ops-test`. They exercise closed-candle isolation, reference ledger parity, lost acknowledgements, replay deduplication, stale feed and gap handling, risk limits, granular commands and signed Access assertions. The suite opens an ephemeral loopback port for HTTP tests. The deployment runbook describes the separate local ingress, backup and rollback checks.

## Storage verification

- Compare worker reports with offline CLI reports using the same source fingerprint, assumptions, orders and executions.
- Exercise the prior research schema with queued jobs, backfill twice, and check that a corrupted snapshot fails verification before replay. Test concurrent uploads and exact decimal values.
- Rebuild the paper execution table from the journal. Compare export rows and verify that an interrupted transaction leaves both records unchanged.

## Paper staging checks

The deterministic Compose check covers authorization, one simulated fill across an abrupt runner exit, stale observations, a release and rollback through one connector, and restoration of both ledgers. The optional live check exercises Kraken connectivity without placing any orders. See the [deployment runbook](docker-deployment.md).

## Equity accounting

The offline equity ledger cases check a split with an open position, cash-dividend entitlement before ex-date fills, settlement on the first replayed session on or after payment, and preservation of net equity across the events. The first ledger slice supports whole shares and rejects fractional split entitlements that need cash-in-lieu data. The equity data and session replay still need to be connected before running an equity strategy.
