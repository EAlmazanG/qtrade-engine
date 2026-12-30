import { request, type Dataset } from './research-contract';
export type Costs = Record<string, string>;
export type Profile = {
  id: string;
  name: string;
  costs: Costs;
  source?: string;
};
export type Market = 'us' | 'spot-EUR' | 'spot-USD';
export function feeMarket(dataset: Dataset): Market | null {
  if (dataset.fee_market !== undefined) return dataset.fee_market;
  const { instrument, source_format } = dataset;
  if (dataset.asset_type === 'index' || instrument.startsWith('^')) return null;
  if (instrument.endsWith('/USD')) return 'spot-USD';
  if (instrument.endsWith('/EUR')) return 'spot-EUR';
  if (
    instrument.includes('/') ||
    source_format === 'pattern-hourly' ||
    source_format === 'pattern-spot-daily'
  )
    return null;
  return 'us';
}

export function feeModel(costs: object) {
  return 'sell_assessment_bps' in costs
    ? 'assessed'
    : 'commission_per_share' in costs
      ? 'shares'
      : 'notional';
}

const basic = ['commission_bps', 'minimum_fee', 'spread_bps', 'slippage_bps'];
const shares = ['commission_per_share', 'maximum_fee_bps'];
const sales = [
  'sell_assessment_bps',
  'sell_assessment_per_share',
  'maximum_sell_share_assessment',
];
export function validCosts(value: unknown, market: Market): value is Costs {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  const costs = value as Record<string, unknown>;
  const model = feeModel(costs);
  if (
    model !== 'notional' &&
    (market !== 'us' || Number(costs.commission_bps) !== 0)
  )
    return false;
  const keys = [
    ...basic,
    ...(model === 'notional' ? [] : shares),
    ...(model === 'assessed' ? sales : []),
  ];
  return (
    Object.keys(value).length === keys.length &&
    keys.every((k) => {
      const raw = costs[k];
      return (
        typeof raw === 'string' &&
        /^(?:\d+(?:\.\d+)?|\.\d+)$/.test(raw) &&
        Number.isFinite(Number(raw))
      );
    }) &&
    Number(costs.spread_bps) / 2 + Number(costs.slippage_bps) < 10000
  );
}

export function selectedFee(form: FormData, dataset = '') {
  const value = (field: string) => {
    const raw = form.get('fee.' + dataset + '.' + field);
    return typeof raw === 'string' && raw ? raw : undefined;
  };
  const id = value('id');
  if (!id) return undefined;
  return {
    id,
    spread_bps: value('spread_bps'),
    slippage_bps: value('slippage_bps'),
    reference_price: value('reference_price'),
    quantity: value('quantity'),
  };
}

function profile(value: unknown, market: Market): Profile {
  if (
    !value ||
    typeof value !== 'object' ||
    !('id' in value) ||
    typeof value.id !== 'string' ||
    !/^[a-f0-9]{64}$/.test(value.id) ||
    !('name' in value) ||
    typeof value.name !== 'string' ||
    !('market' in value) ||
    value.market !== market ||
    !('source' in value) ||
    typeof value.source !== 'string' ||
    (value.source && !value.source.startsWith('https://')) ||
    !('costs' in value) ||
    !value.costs ||
    typeof value.costs !== 'object'
  )
    throw Error();
  const costs = value.costs;
  const complete = value.source
    ? { ...costs, spread_bps: '0', slippage_bps: '0' }
    : costs;
  if (!validCosts(complete, market)) throw Error();
  return {
    id: value.id,
    name: value.name,
    source: value.source,
    costs: costs as Costs,
  };
}

function post(path: string, body: object) {
  return request('fee-profiles' + path, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  });
}
export async function listProfiles(market: Market) {
  const rows = await request('fee-profiles?market=' + market);
  if (!Array.isArray(rows)) throw Error();
  return rows.map((row) => profile(row, market));
}
export async function saveProfile(
  market: Market,
  name: string,
  costs: Costs,
  replace_id?: string,
  legacy = false,
) {
  const result = profile(
    await post('', { market, name, costs, replace_id, legacy }),
    market,
  );
  if (
    result.source ||
    !Object.entries(costs).every(([k, v]) => result.costs[k] === v)
  )
    throw Error();
  return result;
}
export async function deleteProfile(id: string) {
  const result = await post('/' + id + '/delete', { id });
  if (
    !result ||
    typeof result !== 'object' ||
    !('id' in result) ||
    result.id !== id
  )
    throw Error();
}

async function transfer(market: Market) {
  const key = 'qtrade.fees.v1.' + market;
  let raw: string | null;
  try {
    raw = localStorage.getItem(key);
  } catch {
    return;
  }
  if (raw === null) return;
  const rows: unknown = JSON.parse(raw);
  if (!Array.isArray(rows)) throw Error();
  for (const x of rows as unknown[]) {
    if (
      !x ||
      typeof x !== 'object' ||
      !('name' in x) ||
      typeof x.name !== 'string' ||
      !('costs' in x) ||
      !validCosts(x.costs, market)
    )
      throw Error();
    await saveProfile(market, x.name, x.costs, undefined, true);
  }
  if (localStorage.getItem(key) === raw) localStorage.removeItem(key);
}
let pending: Promise<boolean> | undefined;
export function migrateProfiles() {
  pending ??= Promise.allSettled([
    transfer('us'),
    transfer('spot-EUR'),
    transfer('spot-USD'),
  ])
    .then((results) => results.every((x) => x.status === 'fulfilled'))
    .finally(() => {
      pending = undefined;
    });
  return pending;
}

export async function estimateBps(
  market: Market,
  costs: Costs,
  reference_price: string | undefined,
  quantity: string | undefined,
  signal: AbortSignal,
) {
  const result = await request('fee-profiles/estimate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ market, costs, reference_price, quantity }),
    signal,
  });
  if (
    !result ||
    typeof result !== 'object' ||
    !('cost_bps' in result) ||
    typeof result.cost_bps !== 'string' ||
    !/^\d{1,4}\.\d{4}$/.test(result.cost_bps)
  )
    throw Error();
  return result.cost_bps;
}
