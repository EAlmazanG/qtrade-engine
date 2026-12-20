type Job = {
  id: string;
  dataset_id: string;
  status: string;
  created_at: string;
};
export type Row = {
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
