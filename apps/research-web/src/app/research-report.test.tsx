import { fireEvent, render, screen } from '@testing-library/react';
import { EquityChart, visibleIndices } from './equity-chart';
import { report } from './research-contract';
import { ResearchReport } from './research-report';

beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
    this.dispatchEvent(new Event('close'));
  };
});

test('inspects paged fills without hiding rejected or pending signals', () => {
  const signal = { side: 'buy', available_at: '2026-01-01T00:00:00Z' };
  const fills = Array.from({ length: 26 }, (_, i) => ({
    signal,
    filled_at: new Date(Date.UTC(2026, 0, i + 1)).toISOString(),
    quantity: '1',
    reference_price: '12',
    price: '12',
    cash_after: String(500 - 12 * (i + 1)),
    quantity_after: String(i + 1),
    commission: '0',
  }));
  const run = report({
    run_id: 'a'.repeat(64),
    manifest: { instrument: 'TEST', currency: 'USD' },
    terminal: {
      version: 1,
      quantity: '26',
      mark: '12',
      exit_cost: '1',
      liquidation_return: '-0.002',
      closed_trades: 0,
    },
    result: {
      gross_pnl: '0',
      net_pnl: '0',
      total_cost: '0',
      net_return: '0',
      max_drawdown: '0',
      equity_curve: [],
      fills,
      rejections: [
        {
          signal,
          rejected_at: '2026-01-27T00:00:00Z',
          reason: 'insufficient_cash',
        },
      ],
      pending_signal: signal,
    },
  });
  render(<ResearchReport report={run} />);
  expect(screen.getByText(/Open at the end/)).toHaveTextContent('26 × 12 USD');
  expect(screen.getByText(/Estimated exit cost/)).toHaveTextContent(
    'Return if sold at the last close -0.2%',
  );
  expect(screen.queryByRole('button', { name: 'Fill 26' })).toBeNull();
  fireEvent.click(screen.getByText('Next'));
  expect(screen.queryByRole('dialog')).toBeNull();
  expect(screen.queryByText('Reference → fill · USD')).toBeNull();
  fireEvent.click(screen.getByText('00:00:00'));
  expect(screen.getByRole('dialog', { name: 'Fill details' })).toBeVisible();
  expect(screen.getByText('26 of 26 · buy 1 TEST')).toBeVisible();
  fireEvent.click(screen.getByText('← Previous fill'));
  expect(screen.getByText('25 of 26 · buy 1 TEST')).toBeVisible();
  fireEvent.click(screen.getByText('Close ×'));
  expect(screen.queryByRole('dialog')).toBeNull();
  expect(screen.getByRole('button', { name: 'Fill 26' })).toBeVisible();
  fireEvent.change(screen.getByLabelText('Side'), {
    target: { value: 'sell' },
  });
  expect(screen.getByText('No fills match these filters.')).toBeVisible();
  expect(
    screen.getByRole('region', { name: 'Rejected orders' }),
  ).toHaveAttribute('tabindex', '0');
  expect(screen.getByText('insufficient cash')).toBeVisible();
  expect(screen.getByText(/Pending signal/)).toBeVisible();
  fireEvent.click(screen.getByText('Clear filters'));
  fireEvent.change(screen.getByLabelText('Fill date (UTC)'), {
    target: { value: '2026-01-02' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Fill 1' }));
  expect(screen.getByText('1 of 1 · buy 1 TEST')).toBeVisible();
});

test('bounds dense curve drawing while retaining spikes, troughs and endpoints in order', () => {
  const data = new Float64Array(100000).fill(100);
  data[100] = 150;
  data[101] = 20;
  data[52000] = 5;
  data[52001] = 205;
  const indices = Array.from(visibleIndices(data, 320));
  expect(indices.length).toBeLessThanOrEqual(642);
  expect(indices).toEqual([...new Set(indices)].sort((a, b) => a - b));
  expect(indices).toEqual(
    expect.arrayContaining([0, 100, 101, 52000, 52001, 99999]),
  );
  expect([...visibleIndices(data.slice(0, 3), 320)]).toEqual([0, 1, 2]);
});

test('keeps equity values and the selected close aligned on a flat or moving curve', () => {
  const context = jest
    .spyOn(HTMLCanvasElement.prototype, 'getContext')
    .mockReturnValue(null);
  try {
    const points = ['100', '95', '105'].map((net_equity, i) => ({
      net_equity,
      closed_at: '2026-01-0' + (i + 1) + 'T12:00:00Z',
    }));
    const { rerender } = render(
      <EquityChart points={points} currency="USD" initial={0} />,
    );
    const probe = screen.getByRole('slider');
    fireEvent.change(probe, { target: { value: '1' } });
    expect(probe).toHaveAttribute(
      'aria-valuetext',
      '2026-01-02 12:00:00 UTC · 95 USD',
    );
    expect(screen.getByText('105')).toBeVisible();
    rerender(
      <EquityChart
        points={[points[0], points[0]]}
        currency="USD"
        initial={1}
      />,
    );
    expect(screen.getAllByText('100')).toHaveLength(1);
    expect(probe).toHaveAttribute(
      'aria-valuetext',
      '2026-01-01 12:00:00 UTC · 100 USD',
    );
  } finally {
    context.mockRestore();
  }
});
