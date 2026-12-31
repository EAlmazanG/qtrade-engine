import { FeeOrigins } from './fee-origins';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { useState } from 'react';
import { FeePicker } from './fee-picker';
import {
  selectedFee,
  feeMarket,
  validCosts,
  migrateProfiles,
  type Costs,
} from './fee-profiles';
import { PatternFees } from './patterns/pattern-fees';

const friction = { spread_bps: '10', slippage_bps: '5' };
const start = { ...friction, commission_bps: '5', minimum_fee: '1' };
const fixed = {
  id: 'a'.repeat(64),
  market: 'us',
  name: 'IBKR Pro · Fixed',
  source: 'https://example.com',
  costs: {
    commission_bps: '0',
    commission_per_share: '0.005',
    minimum_fee: '1',
    maximum_fee_bps: '100',
    sell_assessment_bps: '0.206',
    sell_assessment_per_share: '0.000195',
    maximum_sell_share_assessment: '9.79',
  },
};
const spot = {
  id: 'b'.repeat(64),
  market: 'spot-EUR',
  source: 'https://example.com',
  name: 'Kraken',
  costs: { commission_bps: '80', minimum_fee: '0' },
};
const legacy = 'qtrade.fees.v1.spot-EUR';
const original = global.fetch;
afterEach(() => {
  localStorage.clear();
  global.fetch = original;
});
function Draft() {
  const [costs, update] = useState<Costs>(start);
  return (
    <>
      <FeePicker
        market="spot-EUR"
        costs={costs}
        apply={(v) => v && update(v)}
      />
      <output>{JSON.stringify(costs)}</output>
    </>
  );
}
test('reads, saves, updates and removes a profile through the database API', async () => {
  const saved = {
    market: 'spot-EUR',
    id: 'c'.repeat(64),
    source: '',
    name: 'My broker',
    costs: { ...friction, ...spot.costs },
  };
  const mock = jest
    .fn()
    .mockImplementation(async (path: string, init?: RequestInit) => ({
      ok: true,
      json: async () =>
        init ? (path.endsWith('delete') ? { id: saved.id } : saved) : [spot],
    }));
  global.fetch = mock;
  render(<Draft />);
  function click(name: string) {
    fireEvent.click(screen.getByRole('button', { name }));
  }
  await screen.findByText('Kraken');
  fireEvent.change(screen.getByLabelText('Fee profile'), {
    target: { value: 'public:Kraken' },
  });
  click('Save profile');
  fireEvent.change(screen.getByLabelText('Platform and plan'), {
    target: { value: saved.name },
  });
  click('Save locally');
  await screen.findByText(saved.name);
  expect(JSON.parse(mock.mock.calls[1][1].body)).toEqual({
    market: 'spot-EUR',
    name: saved.name,
    costs: saved.costs,
    legacy: false,
  });
  expect(localStorage.getItem(legacy)).toBeNull();
  click('Save profile');
  click('Update profile');
  await waitFor(() => expect(screen.getByText('Save profile')).toBeEnabled());
  expect(JSON.parse(mock.mock.calls[2][1].body).replace_id).toBe(saved.id);
  const confirm = jest.spyOn(window, 'confirm').mockReturnValue(true);
  click('Save profile');
  click('Delete profile');
  confirm.mockRestore();
  await waitFor(() => expect(screen.queryByText(saved.name)).toBeNull());
  expect(mock.mock.calls[3][0]).toBe(
    '/api/research/fee-profiles/' + saved.id + '/delete',
  );
});
test('retains the browser copy until the database confirms matching values', async () => {
  const value = JSON.stringify([{ name: 'Broker', costs: start }]);
  localStorage.setItem(legacy, value);
  const saved = {
    id: 'e'.repeat(64),
    name: 'Broker',
    market: 'spot-EUR',
    source: '',
    costs: start,
  };
  global.fetch = jest
    .fn()
    .mockRejectedValueOnce(Error())
    .mockResolvedValueOnce({
      ok: true,
      json: async () => ({ ...saved, costs: { ...start, minimum_fee: '0' } }),
    })
    .mockResolvedValue({ ok: true, json: async () => saved });
  for (let i = 0; i < 2; i++) {
    expect(await migrateProfiles()).toBe(false);
    expect(localStorage.getItem(legacy)).toBe(value);
  }
  expect(await migrateProfiles()).toBe(true);
  expect(localStorage.getItem(legacy)).toBeNull();
});
test('validates fee models against the selected market', () => {
  const costs = { ...friction, ...fixed.costs };
  expect(validCosts(costs, 'spot-EUR')).toBe(false);
  expect(validCosts({ ...costs, minimum_fee: '-1' }, 'us')).toBe(false);
  expect(validCosts({ ...costs, maximum_fee_bps: 'NaN' }, 'us')).toBe(false);
});
test('requires a reference order for per-share study estimates and accepts manual override', async () => {
  global.fetch = jest
    .fn()
    .mockResolvedValueOnce({ ok: true, json: async () => [fixed] })
    .mockResolvedValue({
      ok: true,
      json: async () => ({ cost_bps: '20.2255' }),
    });
  const change = jest.fn();
  const view = render(
    <form>
      <PatternFees market="us" change={change} sharedTargets="A:B" />
    </form>,
  );
  const form = view.container.querySelector('form')!;
  await screen.findByText(fixed.name);
  const profile = screen.getByLabelText('Fee profile');
  fireEvent.change(profile, { target: { value: 'public:IBKR Pro · Fixed' } });
  expect(change).toHaveBeenLastCalledWith('');
  const shared = screen.getByLabelText(
    /Use this fixed percentage/,
  ) as HTMLInputElement;
  expect(shared.checkValidity()).toBe(false);
  fireEvent.click(shared);
  expect(shared.checkValidity()).toBe(true);
  fireEvent.change(screen.getByLabelText('Reference price USD'), {
    target: { value: '100' },
  });
  fireEvent.change(screen.getByLabelText('Quantity whole shares'), {
    target: { value: '10' },
  });
  await waitFor(() => expect(change).toHaveBeenLastCalledWith('0.202255'));
  expect(
    (screen.getByLabelText(/Use this fixed percentage/) as HTMLInputElement)
      .checked,
  ).toBe(false);
  expect(global.fetch).toHaveBeenLastCalledWith(
    '/api/research/fee-profiles/estimate',
    expect.objectContaining({
      method: 'POST',
      body: expect.stringContaining('"quantity":"10"'),
    }),
  );
  expect(selectedFee(new FormData(form))).toEqual({
    id: fixed.id,
    reference_price: '100',
    quantity: '10',
    spread_bps: '0',
    slippage_bps: '0',
  });
  fireEvent.change(profile, { target: { value: '' } });
  expect(selectedFee(new FormData(form))).toBeUndefined();
  expect(screen.queryByLabelText('Reference price USD')).toBeNull();
});
test('keeps malformed legacy data without blocking database profiles', async () => {
  localStorage.setItem(
    legacy,
    JSON.stringify([{ name: 'test', costs: { ...start, unknown: '3' } }]),
  );
  global.fetch = jest
    .fn()
    .mockResolvedValue({ ok: true, json: async () => [spot] });
  render(<Draft />);
  expect(await screen.findByRole('alert')).toBeVisible();
  expect(screen.getByText('Kraken')).toBeVisible();
  expect(localStorage.getItem(legacy)).not.toBeNull();
});

test('keeps unsupported spot quotes and reference indices on manual costs', () => {
  const base = {
    id: 'a'.repeat(64),
    instrument: 'BTC/USDT',
    candle_count: 50,
    first_opened_at: '',
    last_closed_at: '',
  };
  expect(feeMarket(base)).toBeNull();
  expect(feeMarket({ ...base, instrument: 'BTC/USD' })).toBe('spot-USD');
  expect(
    feeMarket({ ...base, instrument: 'TEST', fee_market: null }),
  ).toBeNull();
  const view = render(<PatternFees market={null} change={jest.fn()} />);
  expect(view.container.childElementCount).toBe(0);
});

test('reads historical fee choices only on demand and retries independently', async () => {
  const mock = jest
    .fn()
    .mockRejectedValueOnce(Error())
    .mockResolvedValueOnce({
      ok: true,
      json: async () => [
        {
          digest: 'key',
          profiles: {
            a: {
              instrument: 'TEST',
              profile: { name: 'Archived broker' },
              choice: { reference_price: '100', quantity: '10' },
              cost_bps: '20.0000',
            },
          },
        },
      ],
    });
  global.fetch = mock;
  render(<FeeOrigins kind="patterns" id={fixed.id} />);
  expect(mock).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText('Fee profile history'));
  fireEvent.click(await screen.findByText('Retry'));
  expect(await screen.findByText(/Archived broker/)).toHaveTextContent(
    '10 × 100',
  );
  expect(screen.getByText('Download fee details')).toHaveAttribute(
    'href',
    '/api/research/fee-profiles/origins/patterns/' + fixed.id,
  );
});

test('filters spot tiers by liquidity without silently replacing the applied rate', async () => {
  const profiles = ['Maker', 'Taker'].map((role, i) => ({
    ...spot,
    id: (i ? 'd' : 'e').repeat(64),
    name: 'Kraken Pro · ' + role + ' · $0+',
    costs: { ...spot.costs, commission_bps: i ? '80' : '40' },
  }));
  global.fetch = jest
    .fn()
    .mockResolvedValue({ ok: true, json: async () => profiles });
  render(<Draft />);
  const role = await screen.findByLabelText('Filter by liquidity role');
  fireEvent.change(role, { target: { value: 'Maker' } });
  expect(screen.queryByText(profiles[1].name)).toBeNull();
  fireEvent.change(screen.getByLabelText('Fee profile'), {
    target: { value: 'public:' + profiles[0].name },
  });
  fireEvent.change(role, { target: { value: 'Taker' } });
  expect(screen.getByLabelText('Fee profile')).toHaveValue(
    'public:' + profiles[0].name,
  );
  expect(screen.getByText(profiles[1].name)).toBeInTheDocument();
  expect(screen.getByRole('status')).toHaveTextContent('"commission_bps":"40"');
});
