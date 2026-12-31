export type Dataset = {
  asset_type?: 'stock' | 'etf' | 'index' | 'crypto';
  timeframe?: '1m' | '1h' | '1d';
  instrument_key?: string;
  fee_market?: 'us' | 'spot-EUR' | 'spot-USD' | null;
  research_only?: boolean;
  id: string;
  instrument: string;
  source_format?: string;
  candle_count: number;
  first_opened_at: string;
  last_closed_at: string;
};
export type Field = {
  path: string;
  label: string;
  unit: string;
  default: string;
};
export type Strategy = {
  id: string;
  name: string;
  version: number;
  fields: Field[];
  share_cost_fields?: Field[];
  assessment_cost_fields?: Field[];
};
export type Run = {
  id: string;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
  error_code: string | null;
};
export type Equity = { closed_at: string; net_equity: string };
type Signal = { side: 'buy' | 'sell'; available_at: string };
type Rejection = { signal: Signal; rejected_at: string; reason: string };
export type Fill = {
  filled_at: string;
  signal: Signal;
  quantity_after?: string;
  price: string;
  reference_price: string;
  quantity: string;
  commission: string;
  sell_assessments?: string;
  cash_after: string;
};
export type Terminal = {
  version: 1;
  mark: string;
  quantity: string;
  exit_cost: string;
  liquidation_return: string | null;
  closed_trades: number;
};

export function terminal(value: unknown): value is Terminal {
  return (
    record(value) &&
    value.version === 1 &&
    strings(value, ['mark', 'quantity', 'exit_cost']) &&
    (value.liquidation_return === null ||
      typeof value.liquidation_return === 'string') &&
    typeof value.closed_trades === 'number' &&
    Number.isSafeInteger(value.closed_trades) &&
    value.closed_trades >= 0
  );
}

export type Report = {
  terminal?: Terminal;
  run_id: string;
  manifest: {
    instrument: string;
    currency: 'EUR' | 'USD';
    strategy?: string;
    settings?: string;
  };
  result: {
    gross_pnl: string;
    net_pnl: string;
    total_cost: string;
    net_return: string;
    max_drawdown: string;
    equity_curve: Equity[];
    fills: Fill[];
    rejections?: Rejection[];
    pending_signal?: Signal | null;
  };
};

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function strings(value: Record<string, unknown>, keys: string[]) {
  return keys.every((key) => typeof value[key] === 'string');
}

function dataset(value: unknown): value is Dataset {
  return (
    record(value) &&
    strings(value, ['id', 'instrument', 'first_opened_at', 'last_closed_at']) &&
    (value.source_format === undefined ||
      typeof value.source_format === 'string') &&
    (value.asset_type === undefined ||
      ['stock', 'etf', 'index', 'crypto'].some(
        (x) => x === value.asset_type,
      )) &&
    (value.timeframe === undefined ||
      ['1m', '1h', '1d'].some((x) => x === value.timeframe)) &&
    (value.fee_market == null ||
      ['us', 'spot-EUR', 'spot-USD'].some((x) => x === value.fee_market)) &&
    (value.instrument_key === undefined ||
      typeof value.instrument_key === 'string') &&
    (value.research_only === undefined ||
      typeof value.research_only === 'boolean') &&
    typeof value.candle_count === 'number'
  );
}

function field(value: unknown): value is Field {
  return record(value) && strings(value, ['path', 'label', 'unit', 'default']);
}

function strategy(value: unknown): value is Strategy {
  return (
    record(value) &&
    strings(value, ['id', 'name']) &&
    typeof value.version === 'number' &&
    Array.isArray(value.fields) &&
    value.fields.every(field) &&
    (value.share_cost_fields === undefined ||
      (Array.isArray(value.share_cost_fields) &&
        value.share_cost_fields.every(field))) &&
    (value.assessment_cost_fields === undefined ||
      (Array.isArray(value.assessment_cost_fields) &&
        value.assessment_cost_fields.every(field)))
  );
}

function signal(value: unknown): value is Signal {
  return (
    record(value) &&
    (value.side === 'buy' || value.side === 'sell') &&
    typeof value.available_at === 'string'
  );
}
function rejection(value: unknown): value is Rejection {
  return (
    record(value) &&
    signal(value.signal) &&
    strings(value, ['rejected_at', 'reason'])
  );
}

function fill(value: unknown): value is Fill {
  return (
    record(value) &&
    strings(value, [
      'filled_at',
      'price',
      'reference_price',
      'quantity',
      'commission',
      'cash_after',
    ]) &&
    (value.sell_assessments === undefined ||
      typeof value.sell_assessments === 'string') &&
    (value.quantity_after === undefined ||
      typeof value.quantity_after === 'string') &&
    signal(value.signal)
  );
}

function equity(value: unknown): value is Equity {
  return record(value) && strings(value, ['closed_at', 'net_equity']);
}

export function report(value: unknown): Report {
  if (
    record(value) &&
    typeof value.run_id === 'string' &&
    record(value.manifest) &&
    (value.manifest.currency === undefined ||
      value.manifest.currency === 'EUR' ||
      value.manifest.currency === 'USD') &&
    typeof value.manifest.instrument === 'string' &&
    (value.terminal === undefined || terminal(value.terminal)) &&
    record(value.result) &&
    strings(value.result, [
      'gross_pnl',
      'net_pnl',
      'total_cost',
      'net_return',
      'max_drawdown',
    ]) &&
    Array.isArray(value.result.fills) &&
    value.result.fills.every(fill) &&
    (value.result.pending_signal == null ||
      signal(value.result.pending_signal)) &&
    (value.result.rejections === undefined ||
      (Array.isArray(value.result.rejections) &&
        value.result.rejections.every(rejection))) &&
    Array.isArray(value.result.equity_curve) &&
    value.result.equity_curve.every(equity)
  ) {
    const parameters = value.manifest.parameters;
    const settings =
      record(parameters) && record(parameters.strategy)
        ? parameters.strategy
        : undefined;
    return {
      run_id: value.run_id,
      terminal: value.terminal,
      manifest: {
        instrument: value.manifest.instrument,
        strategy:
          typeof value.manifest.strategy === 'string'
            ? value.manifest.strategy
            : undefined,
        settings:
          settings &&
          typeof settings.fast_period === 'number' &&
          typeof settings.slow_period === 'number'
            ? settings.fast_period + ' / ' + settings.slow_period
            : settings && typeof settings.threshold === 'string'
              ? settings.threshold
              : undefined,
        currency: value.manifest.currency ?? 'EUR',
      },
      result: {
        gross_pnl: String(value.result.gross_pnl),
        net_pnl: String(value.result.net_pnl),
        total_cost: String(value.result.total_cost),
        net_return: String(value.result.net_return),
        max_drawdown: String(value.result.max_drawdown),
        fills: value.result.fills,
        rejections: value.result.rejections,
        pending_signal: value.result.pending_signal,
        equity_curve: value.result.equity_curve,
      },
    };
  }
  throw new Error('The API returned an invalid report');
}

export function run(value: unknown): Run {
  if (
    record(value) &&
    typeof value.id === 'string' &&
    (value.status === 'queued' ||
      value.status === 'running' ||
      value.status === 'completed' ||
      value.status === 'cancelled' ||
      value.status === 'failed') &&
    (value.error_code === null || typeof value.error_code === 'string')
  ) {
    return { id: value.id, status: value.status, error_code: value.error_code };
  }
  throw new Error('The API returned an invalid run');
}

export function datasets(value: unknown): {
  items: Dataset[];
  next_cursor: string | null;
} {
  if (
    record(value) &&
    Array.isArray(value.items) &&
    value.items.every(dataset) &&
    (value.next_cursor === null || typeof value.next_cursor === 'string')
  ) {
    return { items: value.items, next_cursor: value.next_cursor };
  }
  throw new Error('The API returned an invalid dataset catalog');
}

export function strategies(value: unknown): Strategy[] {
  if (
    record(value) &&
    Array.isArray(value.items) &&
    value.items.every(strategy)
  )
    return value.items;
  throw new Error('The API returned an invalid strategy catalog');
}

export class ResearchRequestError extends Error {
  constructor(
    message: string,
    readonly field?: string,
  ) {
    super(message);
  }
}

export async function request(
  path: string,
  options?: RequestInit,
): Promise<unknown> {
  const response = await fetch('/api/research/' + path, options);
  const value: unknown = await response.json();
  if (response.ok) return value;
  if (
    record(value) &&
    record(value.detail) &&
    typeof value.detail.message === 'string'
  ) {
    const field =
      typeof value.detail.field === 'string' ? value.detail.field : undefined;
    throw new ResearchRequestError(value.detail.message, field);
  }
  throw new Error(`Research request failed (${response.status})`);
}

export async function marketCatalog(
  signal: AbortSignal,
  patterns = false,
): Promise<Dataset[]> {
  const items: Dataset[] = [];
  const base = patterns
    ? 'datasets?limit=100&include_patterns=true'
    : 'datasets';
  let path = base;
  const cursors = new Set<string>();
  while (true) {
    const page = datasets(await request(path, { signal }));
    items.push(...page.items);
    const cursor = page.next_cursor;
    if (!cursor) return items;
    if (cursors.has(cursor))
      throw new Error('The API returned an invalid dataset catalog');
    cursors.add(cursor);
    path =
      base + (patterns ? '&' : '?') + 'after=' + encodeURIComponent(cursor);
  }
}
