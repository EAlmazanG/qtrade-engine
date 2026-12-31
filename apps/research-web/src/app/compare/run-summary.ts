export const runId = /^[a-f0-9]{64}$/;

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value))
    throw new Error('The API returned an invalid run summary.');
  return value as Record<string, unknown>;
}

function string(value: unknown): string {
  if (typeof value !== 'string')
    throw new Error('The API returned an invalid run summary.');
  return value;
}

function integer(value: unknown): number {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < 0)
    throw new Error('The API returned an invalid run summary.');
  return value;
}

function decimal(value: unknown): string {
  const text = string(value);
  if (!text || !Number.isFinite(Number(text)))
    throw new Error('The API returned an invalid run summary.');
  return text;
}

export function readSummary(value: unknown, expected: string) {
  const summary = object(value);
  const manifest = object(summary.manifest);
  const parameters = object(manifest.parameters);
  const costs = object(parameters.costs);
  const currency = manifest.currency ?? 'EUR';
  if (summary.run_id !== expected || (currency !== 'EUR' && currency !== 'USD'))
    throw new Error('The API returned an invalid run summary.');

  return {
    id: expected,
    instrument: string(manifest.instrument),
    currency,
    dataset: string(manifest.dataset_sha256),
    source: string(manifest.source_format),
    model: string(manifest.model),
    costModel:
      manifest.cost_model_version === undefined
        ? undefined
        : integer(manifest.cost_model_version),
    strategy: string(manifest.strategy),
    strategyVersion: integer(manifest.strategy_version),
    strategyParameters: Object.entries(object(parameters.strategy))
      .map(
        ([key, value]) =>
          `${key.replaceAll('_', ' ')} ${typeof value === 'number' ? integer(value) : decimal(value)}`,
      )
      .join(' · '),
    interval: integer(manifest.bar_interval_minutes),
    availability: string(
      manifest.availability_policy ?? 'assumed_at_bar_close',
    ),
    from: string(summary.first_opened_at),
    until: string(summary.last_closed_at),
    candles: integer(summary.candle_count),
    initialCash: string(parameters.initial_cash),
    quantity: string(parameters.order_quantity),
    commission:
      costs.commission_per_share === undefined
        ? `${decimal(costs.commission_bps)} bps`
        : `${decimal(costs.commission_per_share)} ${currency}/share · cap ${decimal(costs.maximum_fee_bps)} bps`,
    sellAssessments:
      costs.sell_assessment_bps === undefined
        ? undefined
        : `${decimal(costs.sell_assessment_bps)} bps + ${decimal(costs.sell_assessment_per_share)} ${currency}/share · share cap ${decimal(costs.maximum_sell_share_assessment)} ${currency}`,
    minimum: string(costs.minimum_fee),
    spread: string(costs.spread_bps),
    slippage: string(costs.slippage_bps),
    netReturn: decimal(summary.net_return),
    drawdown: decimal(summary.max_drawdown),
    netPnl: string(summary.net_pnl),
    totalCosts: string(summary.total_cost),
    fills: integer(summary.fill_count),
  };
}

export type RunSummary = ReturnType<typeof readSummary>;

export function sameSample(left: RunSummary, right: RunSummary) {
  return (
    left.instrument === right.instrument &&
    left.currency === right.currency &&
    left.dataset === right.dataset &&
    left.source === right.source &&
    left.interval === right.interval &&
    left.from === right.from &&
    left.until === right.until &&
    left.candles === right.candles
  );
}

const assumptions = [
  ['model', 'Execution model'],
  ['availability', 'Data availability'],
  ['initialCash', 'Starting cash'],
  ['quantity', 'Order quantity'],
  ['costModel', 'Cost model'],
  ['commission', 'Commission'],
  ['sellAssessments', 'Sell assessments'],
  ['minimum', 'Minimum fee'],
  ['spread', 'Spread'],
  ['slippage', 'Slippage per side'],
] as const;

export function changedAssumptions(left: RunSummary, right: RunSummary) {
  return assumptions
    .filter(([key]) => left[key] !== right[key])
    .map(([, label]) => label);
}
