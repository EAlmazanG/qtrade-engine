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
    rejected_orders?: number;
  } | null;
};

type Range = { start: number; stop: number };
export type Fold = {
  training_opened_at?: string;
  training_closed_at?: string;
  validation_opened_at: string;
  validation_closed_at: string;
  selected: string | null;
  selected_periods?: Periods | null;
  window: { training?: Range; validation: Range };
  trials: Trial[];
  validation: { scenario: string; strategy: Trial; benchmark: Trial }[];
};
export type Rules = {
  minimum_fills: number;
  maximum_drawdown: string;
  aggregate?: { folds: number; fills: number; wins: number; lower?: string };
};
export type ExperimentReport = {
  instrument?: string;
  rules?: Rules;
  currency: 'EUR' | 'USD';
  experiment_id: string;
  compounded_net_return: string | null;
  compounded_benchmark_return: string | null;
  proposed_threshold: string | null;
  proposed_periods?: Periods | null;
  folds: Fold[];
  scenarios: string[];
  multipliers?: Record<string, string>;
};

type SelectionDiagnostic = {
  adjusted_p_value: string;
  mean_without_best_fold: string;
  robust: boolean;
};
export type FoldDiagnostic = {
  selection?: SelectionDiagnostic | null;
  family_size?: number;
  experiment_id: string;
  scenario: string;
  fold_count: number;
  paired_fold_count: number;
  mean_net_excess_return: string | null;
  interval_unavailable_reason:
    | 'incomplete_paired_folds'
    | 'insufficient_folds'
    | null;
  intervals: { block_length: number; lower_95: string; upper_95: string }[];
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
      (metrics.rejected_orders === undefined ||
        typeof metrics.rejected_orders === 'number') &&
      [
        'net_return',
        'max_drawdown',
        'exposure',
        'turnover',
        'total_cost',
      ].every((key) => typeof metrics[key] === 'string'))
  );
}
function range(value: unknown): value is Range {
  return (
    record(value) &&
    typeof value.start === 'number' &&
    typeof value.stop === 'number'
  );
}
function fold(value: unknown): value is Fold {
  return (
    record(value) &&
    optionalText(value.selected) &&
    (value.selected_periods == null || periods(value.selected_periods)) &&
    (value.training_opened_at === undefined ||
      typeof value.training_opened_at === 'string') &&
    (value.training_closed_at === undefined ||
      typeof value.training_closed_at === 'string') &&
    typeof value.validation_opened_at === 'string' &&
    typeof value.validation_closed_at === 'string' &&
    record(value.window) &&
    (value.window.training === undefined || range(value.window.training)) &&
    range(value.window.validation) &&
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
    const identity = record(value.identity) ? value.identity : {};
    const source = identity.source_format;
    const specification = identity.specification;
    const limits = record(specification) ? specification.rules : undefined;
    const rules =
      record(limits) &&
      typeof limits.minimum_fills === 'number' &&
      decimal(limits.maximum_drawdown)
        ? {
            minimum_fills: limits.minimum_fills,
            maximum_drawdown: limits.maximum_drawdown,
            aggregate:
              typeof limits.validation_minimum_folds === 'number' &&
              typeof limits.validation_minimum_fills === 'number' &&
              typeof limits.validation_minimum_excess_folds === 'number'
                ? {
                    folds: limits.validation_minimum_folds,
                    fills: limits.validation_minimum_fills,
                    wins: limits.validation_minimum_excess_folds,
                    lower: decimal(limits.validation_minimum_excess_lower_95)
                      ? limits.validation_minimum_excess_lower_95
                      : undefined,
                  }
                : undefined,
          }
        : undefined;
    const stress = record(specification) ? specification.stress : undefined;
    const scenarios = ['base'];
    const multipliers: Record<string, string> = {};
    if (Array.isArray(stress)) {
      for (const row of stress) {
        if (record(row) && typeof row.name === 'string') {
          scenarios.push(row.name);
          if (decimal(row.multiplier)) multipliers[row.name] = row.multiplier;
        }
      }
    }
    return {
      instrument:
        typeof identity.instrument === 'string'
          ? identity.instrument
          : undefined,
      rules,
      currency:
        source === 'us-equity-session' ||
        source === 'us-equity-series' ||
        source === 'us-equity-daily'
          ? 'USD'
          : 'EUR',
      experiment_id: value.experiment_id,
      compounded_net_return: value.compounded_net_return,
      compounded_benchmark_return: value.compounded_benchmark_return,
      proposed_threshold: value.proposed_threshold,
      proposed_periods: value.proposed_periods,
      folds: value.folds,
      scenarios,
      multipliers,
    };
  }
  throw new Error('The API returned an invalid experiment report');
}

function decimal(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    value.trim() !== '' &&
    Number.isFinite(Number(value))
  );
}

function interval(
  value: unknown,
): value is FoldDiagnostic['intervals'][number] {
  return (
    record(value) &&
    (value.block_length === 2 || value.block_length === 3) &&
    decimal(value.lower_95) &&
    decimal(value.upper_95) &&
    Number(value.lower_95) <= Number(value.upper_95)
  );
}

function selection(value: unknown): value is SelectionDiagnostic {
  return (
    record(value) &&
    value.method === 'paired-centered-block-bonferroni-v1' &&
    decimal(value.adjusted_p_value) &&
    Number(value.adjusted_p_value) >= 0 &&
    Number(value.adjusted_p_value) <= 1 &&
    decimal(value.mean_without_best_fold) &&
    typeof value.robust === 'boolean'
  );
}

export function readFoldDiagnostic(
  value: unknown,
  experimentId: string,
  scenario: string,
): FoldDiagnostic {
  if (
    record(value) &&
    value.schema_version === 1 &&
    value.method === 'paired-moving-block-bootstrap-v1' &&
    value.experiment_id === experimentId &&
    value.scenario === scenario &&
    (value.selection == null || selection(value.selection)) &&
    (value.family_size === undefined ||
      (typeof value.family_size === 'number' &&
        Number.isSafeInteger(value.family_size) &&
        value.family_size >= 1)) &&
    typeof value.fold_count === 'number' &&
    typeof value.paired_fold_count === 'number' &&
    (value.mean_net_excess_return === null ||
      decimal(value.mean_net_excess_return)) &&
    (value.interval_unavailable_reason === null ||
      value.interval_unavailable_reason === 'incomplete_paired_folds' ||
      value.interval_unavailable_reason === 'insufficient_folds') &&
    Array.isArray(value.intervals) &&
    value.intervals.every(interval)
  ) {
    return {
      experiment_id: experimentId,
      scenario,
      fold_count: value.fold_count,
      paired_fold_count: value.paired_fold_count,
      selection: value.selection,
      family_size: value.family_size,
      mean_net_excess_return: value.mean_net_excess_return,
      interval_unavailable_reason: value.interval_unavailable_reason,
      intervals: value.intervals,
    };
  }
  throw new Error('The API returned an invalid walk-forward diagnostic');
}
