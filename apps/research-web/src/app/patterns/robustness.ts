import type { Dataset } from '../research-contract';
export type Options = {
  horizons: number[];
  all_frames: boolean;
  auto_pairs: boolean;
  stop: number;
  target: number;
  additional: string[];
};
export type Draft = {
  enabled: boolean;
  horizons: string;
  all: boolean;
  auto: boolean;
  stop: string;
  target: string;
  additional: string[];
};
export function draft(o?: Options): Draft {
  return {
    enabled: !!o,
    horizons: o?.horizons.join(', ') ?? '1, 5, 10, 20, 50',
    all: o?.all_frames ?? true,
    auto: o?.auto_pairs ?? false,
    stop: String((o?.stop ?? 100) / 100),
    target: String((o?.target ?? 200) / 100),
    additional: o?.additional ?? [],
  };
}
export function prepare(
  d: Draft,
  combo: boolean,
  library: Dataset[],
  current: Dataset | undefined,
  frames: number,
) {
  const horizons = d.horizons
    .trim()
    .split(/[,;\s]+/)
    .map(Number)
    .sort((a, b) => a - b);
  const threshold = (v: string) =>
    /^\d{1,2}([.,]\d{1,2})?$/.test(v)
      ? Math.round(Number(v.replace(',', '.')) * 100)
      : 0;
  const options: Options = {
    horizons,
    all_frames: d.all && !combo,
    auto_pairs: d.auto && !combo,
    stop: threshold(d.stop),
    target: threshold(d.target),
    additional: d.additional,
  };
  const assets = library.filter(
    (x) => x.id === current?.id || d.additional.includes(x.id),
  );
  const units = horizons.length * (options.all_frames ? frames : 1);
  const work =
    assets.reduce((n, x) => n + x.candle_count, 0) *
    units *
    (options.auto_pairs ? 4 : 1);
  let issue = '';
  if (
    horizons.length > 10 ||
    new Set(horizons).size !== horizons.length ||
    horizons.some((n) => !Number.isInteger(n) || n < 1 || n > 250)
  )
    issue = 'Enter 1–10 distinct horizons from 1 to 250.';
  else if (!options.stop || !options.target)
    issue = 'Use 0.01–99.99% for both exits.';
  else if (
    assets.length !== d.additional.length + 1 ||
    assets.some((x) => x.source_format !== current?.source_format) ||
    new Set(assets.map((x) => x.instrument)).size !== assets.length
  )
    issue = 'Select distinct assets with the same format.';
  else if (
    assets.length > 4 ||
    assets.some((x) => x.candle_count > 1000000 || x.candle_count < 2) ||
    units * assets.length > 160 ||
    work > 80000000
  )
    issue = 'Reduce the histories, timeframes or horizons.';
  return { options, work, issue: d.enabled ? issue : '' };
}
export type Effect = {
  pairs: number;
  blocks: number;
  wins: number;
  net: number | null;
  excess: number | null;
  adjusted: number | null;
  median_block: number | null;
  interval: [number, number] | null;
};
type Segment = [string, number, number];
export type Finding = {
  pattern: string;
  horizon: number;
  side: 'long' | 'short';
  cost_scenarios: [number, number | null][];
  grade: 'stable' | 'sensitive' | 'unconfirmed' | 'insufficient';
  controls: string[];
  discovery: Effect[];
  validation: Effect[];
  years: Segment[];
  regimes: Segment[];
  exit_net: number | null;
  hits: Record<string, number>;
};
export type Panel = {
  frame: string;
  split: string;
  gap: number;
  block: number;
  overlap: [string, string, number][];
  rows: Finding[];
  searched: { horizon: number; pairs: string[][] }[];
};
export type Asset = {
  id: string;
  instrument: string;
  reports: Panel[];
  first: string;
  last: string;
  bars: number;
};
function object(v: unknown): v is Record<string, unknown> {
  return !!v && typeof v === 'object' && !Array.isArray(v);
}
function numbers(v: unknown) {
  return Array.isArray(v) && v.every(Number.isFinite);
}
function strings(v: unknown) {
  return Array.isArray(v) && v.every((x) => typeof x === 'string');
}
export function options(v: unknown): v is Options {
  return (
    object(v) &&
    numbers(v.horizons) &&
    typeof v.auto_pairs === 'boolean' &&
    typeof v.all_frames === 'boolean' &&
    Number.isSafeInteger(v.stop) &&
    Number.isSafeInteger(v.target) &&
    strings(v.additional)
  );
}
function effect(v: unknown) {
  return (
    object(v) &&
    ['pairs', 'blocks', 'wins'].every((k) => Number.isSafeInteger(v[k])) &&
    ['net', 'excess', 'adjusted', 'median_block'].every(
      (k) => v[k] === null || Number.isFinite(v[k]),
    ) &&
    (v.interval === null ||
      (Array.isArray(v.interval) &&
        v.interval.length === 2 &&
        numbers(v.interval)))
  );
}
function segments(v: unknown, overlap = false) {
  return (
    Array.isArray(v) &&
    v.every(
      (x) =>
        Array.isArray(x) &&
        typeof x[0] === 'string' &&
        (overlap ? typeof x[1] === 'string' : Number.isInteger(x[1])) &&
        Number.isFinite(x[2]),
    )
  );
}
function finding(v: unknown) {
  if (
    !object(v) ||
    !Array.isArray(v.controls) ||
    !v.controls.length ||
    !strings(v.controls)
  )
    return false;
  const count = v.controls.length;
  return (
    Array.isArray(v.cost_scenarios) &&
    v.cost_scenarios.length === 3 &&
    v.cost_scenarios.every(
      (x) =>
        Array.isArray(x) &&
        Number.isFinite(x[0]) &&
        (x[1] === null || Number.isFinite(x[1])),
    ) &&
    typeof v.pattern === 'string' &&
    Number.isSafeInteger(v.horizon) &&
    (v.side === 'long' || v.side === 'short') &&
    typeof v.grade === 'string' &&
    ['stable', 'sensitive', 'unconfirmed', 'insufficient'].includes(v.grade) &&
    [v.discovery, v.validation].every(
      (a) => Array.isArray(a) && a.length === count && a.every(effect),
    ) &&
    segments(v.years) &&
    segments(v.regimes) &&
    object(v.hits) &&
    Object.values(v.hits).every(Number.isInteger) &&
    (v.exit_net === null || Number.isFinite(v.exit_net))
  );
}
function panel(v: unknown) {
  return (
    object(v) &&
    typeof v.frame === 'string' &&
    typeof v.split === 'string' &&
    Number.isInteger(v.block) &&
    Number.isInteger(v.gap) &&
    segments(v.overlap, true) &&
    Array.isArray(v.rows) &&
    v.rows.every(finding) &&
    Array.isArray(v.searched) &&
    v.searched.every(
      (x) =>
        object(x) &&
        Number.isInteger(x.horizon) &&
        Array.isArray(x.pairs) &&
        x.pairs.every(strings),
    )
  );
}
export function assets(v: unknown): v is Asset[] {
  return (
    Array.isArray(v) &&
    v.length > 0 &&
    v.every(
      (x) =>
        object(x) &&
        typeof x.instrument === 'string' &&
        typeof x.id === 'string' &&
        typeof x.first === 'string' &&
        typeof x.last === 'string' &&
        Number.isInteger(x.bars) &&
        Array.isArray(x.reports) &&
        x.reports.length &&
        x.reports.every(panel),
    )
  );
}
