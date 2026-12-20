export type Job = {
  configuration?: string;
  id: string;
  dataset_id: string;
  status: string;
  created_at: string;
};
export type Row = {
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
  id: string;
  config: {
    combination?: string[];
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
export function catalog(v: unknown) {
  if (obj(v) && strings(v.events)) return v.events;
  throw Error('Invalid catalog');
}
export function settings(item: Job) {
  const value: unknown = JSON.parse(item.configuration ?? '{}');
  if (!obj(value)) throw Error('Invalid configuration');
  return {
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
