import { fireEvent, render, screen } from '@testing-library/react';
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
  expect(screen.getByText('insufficient cash')).toBeVisible();
  expect(screen.getByText(/Pending signal/)).toBeVisible();
  fireEvent.click(screen.getByText('Clear filters'));
  fireEvent.change(screen.getByLabelText('Fill date (UTC)'), {
    target: { value: '2026-01-02' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Fill 1' }));
  expect(screen.getByText('1 of 1 · buy 1 TEST')).toBeVisible();
});
