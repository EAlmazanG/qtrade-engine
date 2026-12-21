import { assets, options, type Asset, type Options } from './robustness';
export type Job = {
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
export type Report = {
  assets?: Asset[];
  id: string;
  config: {
    robustness?: Options;
    combination?: string[];
    source?: string;
    clock?: string;
    embargo_bars?: number;
    instrument: string;
    bars: number;
    first: string;
    last: string;
    cost_bps: string;
    studies: number;
  };
  family_size: number;
  results: Row[];
};
function obj(v: unknown): v is Record<string, unknown> {
  return !!v && typeof v === 'object';
}
function id(v: unknown) {
  return typeof v === 'string' && /^[a-f0-9]{64}$/.test(v);
}
export function job(v: unknown): Job {
  if (
    obj(v) &&
    id(v.id) &&
    id(v.dataset_id) &&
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
      ((v.assets === undefined && c.robustness === undefined) ||
        (assets(v.assets) && options(c.robustness))) &&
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
};
export function catalog(v: unknown): Catalog {
  if (!obj(v) || !strings(v.events)) throw Error('Invalid catalog');
  const frames: Record<string, string[]> = {};
  if (obj(v.frames))
    for (const [key, items] of Object.entries(v.frames)) {
      if (obj(items)) frames[key] = Object.keys(items);
    }
  return {
    events: v.events,
    states: strings(v.states) ? v.states : [],
    nativeOnly: strings(v.native_only) ? v.native_only : [],
    frames,
  };
}
export function resolution(source?: string) {
  if (source === 'us-equity-daily' || source === 'pattern-daily')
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
export function settings(item: Job) {
  const value: unknown = JSON.parse(item.configuration ?? '{}');
  if (!obj(value)) throw Error('Invalid configuration');
  return {
    robustness: options(value.robustness) ? value.robustness : undefined,
    parent: id(value.parent_id) ? String(value.parent_id) : undefined,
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
