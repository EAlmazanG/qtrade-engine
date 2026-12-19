import { fireEvent, render, screen } from '@testing-library/react';

import { RunComparison } from './run-comparison';

const left = 'a'.repeat(64);
const right = 'b'.repeat(64);

function summary(id: string, equity = false) {
  return {
    run_id: id,
    manifest: {
      instrument: equity ? 'AAPL' : 'BTC/EUR',
      currency: equity ? 'USD' : undefined,
      dataset_sha256: (equity ? 'c' : 'd').repeat(64),
      source_format: equity ? 'us-equity-session' : 'kraken-ohlcvt',
      model: 'next-open',
      strategy: 'close-threshold',
      strategy_version: 1,
      bar_interval_minutes: equity ? 1 : 60,
      parameters: {
        strategy: { threshold: '110' },
        initial_cash: '1000',
        order_quantity: '2',
        costs: {
          commission_bps: equity ? '0' : '50',
          ...(equity
            ? { commission_per_share: '0.0035', maximum_fee_bps: '100' }
            : {}),
          minimum_fee: '1',
          spread_bps: '20',
          slippage_bps: '5',
        },
      },
    },
    first_opened_at: '2026-11-27T14:30:00Z',
    last_closed_at: '2026-11-27T18:00:00Z',
    candle_count: 210,
    net_return: '0.012',
    max_drawdown: '0.02',
    net_pnl: '12',
    total_cost: '2.5',
    fill_count: 1,
  };
}

afterEach(() => {
  jest.restoreAllMocks();
  window.history.replaceState(null, '', '/compare');
});

test('compares saved runs with their own currency and historical context', async () => {
  const request = jest.fn().mockImplementation(async (url: string) => {
    if (url.includes('runs/summaries?'))
      return { ok: true, json: async () => ({ items: [], next_cursor: null }) };
    const id = url.split('/').at(-2) ?? '';
    return { ok: true, json: async () => summary(id, id === right) };
  });
  const originalFetch = global.fetch;
  global.fetch = request;
  try {
    render(<RunComparison initialLeft={left} initialRight="" />);
    fireEvent.change(screen.getByLabelText('Second run ID'), {
      target: { value: right },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Compare runs' }));
    expect(await screen.findByText(/historical samples differ/i)).toBeVisible();
    const help = screen.getByRole('button', { name: 'About Max drawdown' });
    fireEvent.focus(help);
    expect(screen.getByRole('tooltip')).toHaveTextContent('Lower is better');
    fireEvent.keyDown(help, { key: 'Escape' });
    expect(screen.queryByRole('tooltip')).toBeNull();
    expect(screen.getByText('12 EUR')).toBeVisible();
    expect(screen.getByText('12 USD')).toBeVisible();
    expect(screen.getByText('0.0035 USD/share · cap 100 bps')).toBeVisible();
    expect(screen.getByText('50 bps')).toBeVisible();
    expect(
      screen.getByRole('link', { name: `Open run ${left}` }),
    ).toHaveAttribute('href', `/?run=${left}`);
    expect(window.location.search).toBe(`?left=${left}&right=${right}`);
    expect(
      request.mock.calls.filter(([url]) => String(url).endsWith('/summary')),
    ).toHaveLength(2);
  } finally {
    global.fetch = originalFetch;
  }
});

test('a saved comparison restores both runs and identifies identical samples', async () => {
  const originalFetch = global.fetch;
  global.fetch = jest.fn().mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => summary(url.split('/').at(-2) ?? ''),
  }));
  try {
    render(<RunComparison initialLeft={left} initialRight={right} />);
    expect(screen.getByRole('status')).toHaveTextContent('Loading saved runs');
    expect(await screen.findByText(/same historical sample/i)).toBeVisible();
  } finally {
    global.fetch = originalFetch;
  }
});
