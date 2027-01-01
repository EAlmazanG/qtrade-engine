type Plan = Record<string, number>;

export const labels = {
  training_bars: 'Training',
  test_bars: 'Validation',
  gap_bars: 'Gap',
  warmup_bars: 'Warm-up',
};

function parse(text: string) {
  try {
    const value: unknown = JSON.parse(text);
    if (!value || typeof value !== 'object' || !('windows' in value)) return;
    const windows = value.windows;
    if (!windows || typeof windows !== 'object') return;
    const plan: Plan = {};
    for (const [name, count] of Object.entries(windows)) {
      if (
        typeof count !== 'number' ||
        !Number.isSafeInteger(count) ||
        count < 0
      )
        return;
      plan[name] = count;
    }
    if (Object.keys(labels).every((name) => name in plan))
      return { value, plan };
  } catch {
    return;
  }
}

export function fitWindows(
  bars: number,
  warm: number,
  gap: number,
  windows: number,
) {
  const available = bars - warm - gap;
  if (
    !Number.isSafeInteger(windows) ||
    windows < 2 ||
    available < 2 * windows + 2
  )
    return;
  const test = Math.max(2, Math.floor(available / (windows + 2)));
  return { training_bars: available - windows * test, test_bars: test };
}

export function estimate(text: string, bars: number) {
  const parsed = parse(text);
  if (!parsed) return;
  const { plan, value } = parsed;
  const {
    training_bars: train,
    test_bars: test,
    gap_bars: gap,
    warmup_bars: warm,
  } = plan;
  const count =
    test >= 2 && train >= 2
      ? Math.max(0, Math.floor((bars - warm - train - gap) / test))
      : 0;
  const grid =
    'period_grid' in value
      ? value.period_grid
      : 'thresholds' in value
        ? value.thresholds
        : null;
  const stress = 'stress' in value ? value.stress : null;
  const budget = 'budget' in value ? value.budget : null;
  const candidates = Array.isArray(grid)
    ? new Set(
        grid.map((item: unknown) => {
          if (typeof item === 'string')
            return item
              .replace(/^0+(?=\d)/, '')
              .replace(/(\.\d*?)0+$/, '$1')
              .replace(/\.$/, '');
          if (
            item &&
            typeof item === 'object' &&
            'slow_period' in item &&
            'fast_period' in item
          )
            return String(item.fast_period) + '/' + String(item.slow_period);
          return JSON.stringify(item);
        }),
      ).size
    : 0;
  const requiredWarmup = Array.isArray(grid)
    ? grid.reduce(
        (longest: number, item: unknown) =>
          item &&
          typeof item === 'object' &&
          'slow_period' in item &&
          typeof item.slow_period === 'number'
            ? Math.max(longest, item.slow_period - 1)
            : longest,
        0,
      )
    : 0;
  const comparisons = Array.isArray(stress) ? 2 * (1 + stress.length) : 0;
  const replays = count * (candidates + comparisons);
  const work =
    count * (candidates * (train + warm) + comparisons * (test + warm));
  const limits =
    budget &&
    typeof budget === 'object' &&
    'max_bar_work' in budget &&
    typeof budget.max_bar_work === 'number' &&
    'max_replays' in budget &&
    typeof budget.max_replays === 'number'
      ? {
          ...budget,
          max_bar_work: budget.max_bar_work,
          max_replays: budget.max_replays,
        }
      : undefined;
  const rules =
    'rules' in value && value.rules && typeof value.rules === 'object'
      ? value.rules
      : {};
  const requiredFolds = Math.max(
    'validation_minimum_excess_lower_95' in rules ? 12 : 2,
    'validation_minimum_folds' in rules
      ? Number(rules.validation_minimum_folds)
      : 0,
    'validation_minimum_excess_folds' in rules
      ? Number(rules.validation_minimum_excess_folds)
      : 0,
  );
  const exceeded =
    !!limits && (replays > limits.max_replays || work > limits.max_bar_work);
  return {
    value,
    plan,
    count,
    requiredWarmup,
    requiredFolds,
    candidates,
    replays,
    work,
    limits,
    exceeded,
    stress,
  };
}
export type Estimate = NonNullable<ReturnType<typeof estimate>>;
