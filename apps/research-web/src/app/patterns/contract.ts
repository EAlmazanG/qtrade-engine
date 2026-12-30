import { assets, options, type Asset, type Options } from './robustness';
export type ResearchPlan = {
  question: string;
  preregistration?: string;
  budget: number;
  external: number;
};
export function isPlan(v: unknown): v is ResearchPlan {
  return (
    obj(v) &&
    typeof v.question === 'string' &&
    (v.preregistration === undefined || id(v.preregistration)) &&
    Number.isSafeInteger(v.budget) &&
    Number.isSafeInteger(v.external)
  );
}
const phases = {
  context: 'Loading context',
  loading: 'Reading prices',
  scanning: 'Testing patterns',
  completed: 'Completed',
};
const errors = {
  context_failed: 'Could not load context',
  loading_failed: 'Could not read prices',
  configuration_failed: 'Invalid study settings',
  scanning_failed: 'Pattern calculation failed',
};
export type Job = {
  progress?: {
    phase: keyof typeof phases;
    completed: number;
    total: number;
  } | null;
  error_code?: keyof typeof errors | null;
  configuration?: string;
  id: string;
  dataset_id: string;
  status: string;
  created_at: string;
};
export type Row = {
  examples?: { signal: string; matched_closes?: Record<string, string> }[];
  comparator?: string;
  eligible_controls?: number;
  pattern: string;
  horizon: number;
  status: string;
  occurrences: number;
  pairs: number;
  blocks: number;
  positive_blocks: number;
  censored: number;
  hit_rate: number | null;
  mean_net_bps: number | null;
  median_net_bps: number | null;
  control_bps: number | null;
  excess_bps: number | null;
  adjusted_p: number | null;
  favorable_bps: number | null;
  adverse_bps: number | null;
};
export type ContextRule = {
  dataset_id: string;
  condition: string;
  max_age_minutes: number;
};
function contexts(value: unknown): value is ContextRule[] {
  return (
    Array.isArray(value) &&
    value.length <= 3 &&
    value.every(
      (x) =>
        obj(x) &&
        id(x.dataset_id) &&
        typeof x.condition === 'string' &&
        Number.isSafeInteger(x.max_age_minutes),
    )
  );
}
export type Report = {
  assets?: Asset[];
  id: string;
  config: {
    research_plan?: ResearchPlan;
    robustness?: Options;
    contexts?: ContextRule[];
    combination?: string[];
    source?: string;
    calendar_sha256?: string | null;
    calendars?: Record<string, string | null>;
    clock?: string;
    embargo_bars?: number;
    instrument: string;
    bars: number;
    first: string;
    last: string;
    cost_bps: string;
    additional_costs?: Record<string, string>;
    studies: number;
  };
  family_size: number;
  results: Row[];
};
export function obj(v: unknown): v is Record<string, unknown> {
  return !!v && typeof v === 'object';
}
function id(v: unknown) {
  return typeof v === 'string' && /^[a-f0-9]{64}$/.test(v);
}
export function studyStatus(item: Job, t: (key: string) => string) {
  if (item.status === 'failed' && item.error_code)
    return t(errors[item.error_code]);
  if (item.status !== 'running' || !item.progress) return t(item.status);
  const { phase, completed, total } = item.progress;
  return (
    t(phases[phase]) +
    (total > 1
      ? ' · ' + t('Histories processed') + ' ' + completed + '/' + total
      : '')
  );
}

function validProgress(v: unknown) {
  return (
    v == null ||
    (obj(v) &&
      typeof v.phase === 'string' &&
      Object.hasOwn(phases, v.phase) &&
      typeof v.completed === 'number' &&
      Number.isSafeInteger(v.completed) &&
      v.completed >= 0 &&
      typeof v.total === 'number' &&
      Number.isSafeInteger(v.total) &&
      v.total > 0 &&
      v.completed <= v.total)
  );
}

export function job(v: unknown): Job {
  if (
    obj(v) &&
    id(v.id) &&
    id(v.dataset_id) &&
    validProgress(v.progress) &&
    (v.error_code == null ||
      (typeof v.error_code === 'string' &&
        Object.hasOwn(errors, v.error_code))) &&
    (v.configuration === undefined || typeof v.configuration === 'string') &&
    typeof v.created_at === 'string' &&
    typeof v.status === 'string' &&
    ['queued', 'running', 'failed', 'cancelled', 'completed'].includes(v.status)
  )
    return v as Job;
  throw Error('Invalid study');
}
export function jobs(v: unknown) {
  if (Array.isArray(v)) return v.map(job);
  throw Error('Invalid history');
}
function row(v: unknown): v is Row {
  return (
    obj(v) &&
    (v.examples === undefined ||
      (Array.isArray(v.examples) &&
        v.examples.every(
          (x: unknown) =>
            obj(x) &&
            typeof x.signal === 'string' &&
            (x.matched_closes === undefined ||
              (obj(x.matched_closes) &&
                strings(Object.values(x.matched_closes)))),
        ))) &&
    (v.comparator === undefined || typeof v.comparator === 'string') &&
    (v.eligible_controls === undefined ||
      Number.isSafeInteger(v.eligible_controls)) &&
    typeof v.pattern === 'string' &&
    typeof v.status === 'string' &&
    [
      'horizon',
      'occurrences',
      'pairs',
      'blocks',
      'positive_blocks',
      'censored',
    ].every((k) => Number.isSafeInteger(v[k])) &&
    [
      'mean_net_bps',
      'median_net_bps',
      'control_bps',
      'excess_bps',
      'hit_rate',
      'adjusted_p',
      'favorable_bps',
      'adverse_bps',
    ].every((k) => v[k] === null || Number.isFinite(v[k]))
  );
}
export function report(v: unknown): Report {
  if (
    obj(v) &&
    id(v.id) &&
    Number.isSafeInteger(v.family_size) &&
    Array.isArray(v.results) &&
    v.results.every(row)
  ) {
    const c = v.config;
    if (
      obj(c) &&
      (c.research_plan === undefined || isPlan(c.research_plan)) &&
      ((v.assets === undefined && c.robustness === undefined) ||
        (assets(v.assets) && options(c.robustness))) &&
      (c.additional_costs === undefined ||
        assetCosts(c.additional_costs, c.robustness)) &&
      (c.contexts === undefined || contexts(c.contexts)) &&
      (c.calendar_sha256 == null || id(c.calendar_sha256)) &&
      (c.calendars === undefined ||
        (obj(c.calendars) &&
          !Array.isArray(c.calendars) &&
          Object.entries(c.calendars).every(
            ([key, v]) => id(key) && (v === null || id(v)),
          ))) &&
      (c.source === undefined || typeof c.source === 'string') &&
      (c.clock === undefined || typeof c.clock === 'string') &&
      (c.embargo_bars === undefined || Number.isSafeInteger(c.embargo_bars)) &&
      (c.combination === undefined || strings(c.combination)) &&
      ['instrument', 'first', 'last', 'cost_bps'].every(
        (k) => typeof c[k] === 'string',
      ) &&
      Number.isSafeInteger(c.bars) &&
      Number.isSafeInteger(c.studies)
    )
      return v as Report;
  }
  throw Error('Invalid report');
}
function strings(v: unknown): v is string[] {
  return Array.isArray(v) && v.every((x) => typeof x === 'string');
}
export type Catalog = {
  events: string[];
  states: string[];
  frames: Record<string, string[]>;
  nativeOnly: string[];
  horizons: number[];
  defaults?: Options;
};
function validHorizons(values: unknown): values is number[] {
  return (
    Array.isArray(values) &&
    values.length > 0 &&
    values.length <= 10 &&
    values.every(
      (n, i) =>
        Number.isSafeInteger(n) &&
        n >= 1 &&
        n <= 250 &&
        (i === 0 || n > values[i - 1]),
    )
  );
}

export function catalog(v: unknown): Catalog {
  if (!obj(v) || !strings(v.events)) throw Error('Invalid catalog');
  const horizons = v.horizons === undefined ? [1, 5, 10, 20] : v.horizons;
  const defaults = v.robust_defaults;
  if (
    !validHorizons(horizons) ||
    (defaults !== undefined &&
      (!options(defaults) ||
        !validHorizons(defaults.horizons) ||
        defaults.additional.length > 0 ||
        [defaults.stop, defaults.target].some((n) => n < 1 || n >= 10000)))
  )
    throw Error('Invalid study defaults');
  const frames: Record<string, string[]> = {};
  if (obj(v.frames))
    for (const [key, items] of Object.entries(v.frames)) {
      if (obj(items)) frames[key] = Object.keys(items);
    }
  return {
    events: v.events,
    horizons,
    defaults,
    states: strings(v.states) ? v.states : [],
    nativeOnly: strings(v.native_only) ? v.native_only : [],
    frames,
  };
}
export function resolution(source?: string) {
  if (source === 'pattern-minute') return 'minute';
  if (
    source === 'pattern-spot-daily' ||
    source === 'us-equity-daily' ||
    source === 'pattern-daily'
  )
    return 'daily';
  return source?.startsWith('us-equity-') ? 'minute' : 'hourly';
}
export function baseUnit(source?: string) {
  return { minute: '1m', hourly: '1h', daily: '1d' }[resolution(source)];
}
export function decode(key: string) {
  const [event, spec] = key.split('@');
  const [frame, n, lag] = (spec ?? 'base:1:0').split(':');
  return { event, frame, n: Number(n), lag: Number(lag) };
}
export function encode(rule: ReturnType<typeof decode>, catalog: Catalog) {
  const { event, frame, n, lag } = rule;
  return frame === 'base' &&
    n === 1 &&
    lag === 0 &&
    !catalog.states.includes(event)
    ? event
    : event + '@' + frame + ':' + n + ':' + lag;
}
export function checkSelection(
  selection: string[],
  catalog: Catalog,
  frames: string[],
) {
  const rules = selection.map(decode);
  if (
    rules.some(
      (x) =>
        !frames.includes(x.frame) ||
        (x.frame !== 'base' && catalog.nativeOnly.includes(x.event)),
    )
  )
    return 'Check the timeframe for this history.';
  if (
    rules.some((x, i) =>
      rules.some(
        (y, j) =>
          i !== j &&
          x.frame === y.frame &&
          x.event === y.event &&
          Math.max(x.lag, y.lag) < Math.min(x.lag + x.n, y.lag + y.n),
      ),
    )
  )
    return 'Choose distinct timeframes or non-overlapping windows.';
  const first = frames.find((f) => rules.some((x) => x.frame === f));
  if (
    rules.length &&
    !rules.some(
      (x) =>
        x.frame === first &&
        x.n === 1 &&
        !x.lag &&
        !catalog.states.includes(x.event),
    )
  )
    return 'Keep one current event on the shortest timeframe.';
  return '';
}
function assetCosts(
  value: unknown,
  plan: unknown,
): value is Record<string, string> {
  return (
    obj(value) &&
    options(plan) &&
    plan.additional.length > 0 &&
    Object.keys(value).length === plan.additional.length &&
    plan.additional.every((key) => {
      const rate = value[key];
      return (
        id(key) &&
        typeof rate === 'string' &&
        /^\d+(?:\.\d{1,4})?$/.test(rate) &&
        Number(rate) < 10000
      );
    })
  );
}

export function settings(item: Job) {
  const value: unknown = JSON.parse(item.configuration ?? '{}');
  if (!obj(value)) throw Error('Invalid configuration');
  if (
    value.additional_costs !== undefined &&
    !assetCosts(value.additional_costs, value.robustness)
  )
    throw Error('Invalid asset costs');
  return {
    additionalCosts: value.additional_costs,
    plan: isPlan(value.research_plan) ? value.research_plan : undefined,
    robustness: options(value.robustness) ? value.robustness : undefined,
    parent: id(value.parent_id) ? String(value.parent_id) : undefined,
    contexts: contexts(value.contexts) ? value.contexts : [],
    names: strings(value.combination) ? value.combination : [],
    cost: typeof value.cost_bps === 'string' ? value.cost_bps : '',
    studies: typeof value.studies === 'number' ? value.studies : 1,
  };
}
export function candidate(rows: Row[]) {
  return (
    rows.length > 0 &&
    rows.every((r) => r.status === 'positive' && (r.mean_net_bps ?? 0) > 0)
  );
}

export function toBasisPoints(percent: string) {
  const value = percent.trim().replace(',', '.');
  if (!/^(?:\d+(?:\.\d{1,6})?|\.\d{1,6})$/.test(value) || Number(value) >= 100)
    return null;
  return String(Number((Number(value) * 100).toFixed(4)));
}

export function costPercent(bps: string, language: string) {
  return bps
    ? (Number(bps) / 100).toLocaleString(language, {
        useGrouping: false,
        maximumFractionDigits: 6,
      })
    : '';
}
