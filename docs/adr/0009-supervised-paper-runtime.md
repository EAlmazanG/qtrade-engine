# ADR 0009 · Supervised paper runtime

## Decision

Use one paper account and one writer. The runner consumes public hourly market data and uses the versioned close-threshold or moving average crossover and the cost model from the reference engine. Orders exist only in an isolated simulated venue. The runtime has no trading account credentials. [Kraken public OHLC contract](https://docs.kraken.com/api-reference/market-data/get-ohlc-data).

The moving average reconstructs its state from a contiguous tail of up to 719 closed hourly bars, reserving one row in the documented 720-entry Kraken REST response for the current unclosed bar. The runner requests the full configured tail at startup, at each new hour and when a short poll disagrees with its overlapping cached closes. Within an hour, matching short polls refresh the current quote and reuse the validated history in memory. Missing warm-up history prevents new exposure and reports `warming_up`. The paper feed requires trades in the current and preceding hours before it exposes a quote. A zero-trade hour resets the usable history at the next observed trade series, so a carried-forward provider price cannot trigger a fill or seed a moving average.

Separate the paper venue ledger from the operational journal. The runner records the candle decision and order intent in one durable transaction before it calls the venue. The venue applies an order and its balance effects atomically under an idempotency key. The runner looks up unresolved intents after a timeout or restart. An absent order becomes unsubmitted and awaits an explicit cancellation. Partial or divergent state blocks new exposure. The runner uses a private filesystem lock to prevent concurrent writers.

A decision uses closed candles only. With a fresh snapshot received within the next-open tolerance, the model simulates execution at the reported opening with configured costs. This is a paper convention. Record when the opening was observed. Skip a missed opening and the first observation after an hourly gap. Treat the current candle's latest trade as the manual simulated close reference. Risk checks enforce cash, quantity, notional and loss limits on the one account.

An operator records the quality criteria and observation interval before a supervised trial. The local review binds them to the evidence-linked configuration and checks the journal against the simulated fills. A period becomes eligible for acceptance after its exclusive end.

The API stores authorized commands before the runner consumes them. Pause blocks automatic decisions while reconciliation continues. Cancel applies to unsubmitted intents. Close is a separate simulated sell command and skips the automatic signal for that cycle. Resume requires a fresh feed, reconciled state and valid exposure limits. The panel reads confirmed modes and command outcomes.

## Deployment

Run the web gateway, API and runner in their own Compose project. The web exposes the same origin used by the portal link. The API validates Cloudflare Access assertions and maps approved subjects to roles. The runner alone mounts the simulated venue database. The operations API and runner share a local SQLite volume for audit and commands. The public feed and Access key refresh use separate network paths. No service publishes a host port.

SQLite is appropriate for one effective writer per account and a small paper runtime. Back up the two SQLite files together from a quiesced stack. Multiple accounts, broker-side outstanding orders and venue execution details require additional contracts before a real pilot. [Deployment and recovery](../runbooks/docker-deployment.md).
