type Status = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';

export type Job = {
  id: string;
  status: Status;
  completed_replays: number;
  planned_replays: number;
  error_code: string | null;
};

type Periods = { fast_period: number; slow_period: number };

export type Trial = {
  id: string;
  threshold: string | null;
  periods?: Periods;
  status: string;
  reason: string | null;
  metrics: {
    net_return: string;
    max_drawdown: string;
    exposure: string;
    turnover: string;
    total_cost: string;
    fills: number;
  } | null;
};

type Fold = {
  validation_opened_at: string;
  validation_closed_at: string;
  selected: string | null;
  selected_periods?: Periods | null;
  window: { validation: { start: number; stop: number } };
  trials: Trial[];
  validation: { scenario: string; strategy: Trial; benchmark: Trial }[];
};
export type ExperimentReport = {
  currency: 'EUR' | 'USD';
  experiment_id: string;
  compounded_net_return: string | null;
  compounded_benchmark_return: string | null;
  proposed_threshold: string | null;
  proposed_periods?: Periods | null;
  folds: Fold[];
};

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}
function optionalText(value: unknown): value is string | null {
  return typeof value === 'string' || value === null;
}
function periods(value: unknown): value is Periods {
  return (
    record(value) &&
    typeof value.fast_period === 'number' &&
    Number.isInteger(value.fast_period) &&
    typeof value.slow_period === 'number' &&
    Number.isInteger(value.slow_period) &&
    value.fast_period > 0 &&
    value.fast_period < value.slow_period
  );
}
function job(value: unknown): value is Job {
  return (
    record(value) &&
    typeof value.id === 'string' &&
    ['queued', 'running', 'completed', 'failed', 'cancelled'].some(
      (item) => item === value.status,
    ) &&
    typeof value.completed_replays === 'number' &&
    typeof value.planned_replays === 'number' &&
    optionalText(value.error_code)
  );
}
function trial(value: unknown): value is Trial {
  if (
    !record(value) ||
    typeof value.id !== 'string' ||
    typeof value.status !== 'string' ||
    !optionalText(value.threshold) ||
    (value.periods !== undefined && !periods(value.periods)) ||
    !optionalText(value.reason)
  )
    return false;
  const metrics = value.metrics;
  return (
    metrics === null ||
    (record(metrics) &&
      typeof metrics.fills === 'number' &&
      [
        'net_return',
        'max_drawdown',
        'exposure',
        'turnover',
        'total_cost',
      ].every((key) => typeof metrics[key] === 'string'))
  );
}
function fold(value: unknown): value is Fold {
  return (
    record(value) &&
    optionalText(value.selected) &&
    (value.selected_periods == null || periods(value.selected_periods)) &&
    typeof value.validation_opened_at === 'string' &&
    typeof value.validation_closed_at === 'string' &&
    record(value.window) &&
    record(value.window.validation) &&
    typeof value.window.validation.start === 'number' &&
    typeof value.window.validation.stop === 'number' &&
    Array.isArray(value.trials) &&
    value.trials.every(trial) &&
    Array.isArray(value.validation) &&
    value.validation.every(
      (comparison: unknown) =>
        record(comparison) &&
        typeof comparison.scenario === 'string' &&
        trial(comparison.strategy) &&
        trial(comparison.benchmark),
    )
  );
}
export function readJob(value: unknown): Job {
  if (job(value)) return value;
  throw new Error('The API returned an invalid experiment');
}
export function readHistory(value: unknown): Job[] {
  if (record(value) && Array.isArray(value.items) && value.items.every(job))
    return value.items;
  throw new Error('The API returned an invalid experiment catalog');
}
export function readReport(value: unknown): ExperimentReport {
  if (
    record(value) &&
    value.schema_version === 1 &&
    typeof value.experiment_id === 'string' &&
    optionalText(value.compounded_net_return) &&
    optionalText(value.compounded_benchmark_return) &&
    optionalText(value.proposed_threshold) &&
    (value.proposed_periods == null || periods(value.proposed_periods)) &&
    Array.isArray(value.folds) &&
    value.folds.every(fold)
  ) {
    const source = record(value.identity)
      ? value.identity.source_format
      : undefined;
    return {
      currency:
        source === 'us-equity-session' || source === 'us-equity-series'
          ? 'USD'
          : 'EUR',
      experiment_id: value.experiment_id,
      compounded_net_return: value.compounded_net_return,
      compounded_benchmark_return: value.compounded_benchmark_return,
      proposed_threshold: value.proposed_threshold,
      proposed_periods: value.proposed_periods,
      folds: value.folds,
    };
  }
  throw new Error('The API returned an invalid experiment report');
}
