import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ExperimentResults } from './results';
import type { Fold } from './contract';

const mockPush = jest.fn();
jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: mockPush }),
}));

test('tracks a skipped validation from one training window to the comparison', () => {
  const fold: Fold = {
    validation_opened_at: '2025-01-02T00:00:00Z',
    validation_closed_at: '2025-01-03T00:00:00Z',
    window: { validation: { start: 10, stop: 20 } },
    selected: null,
    validation: [],
    trials: [
      {
        id: 'one',
        threshold: '10',
        status: 'rejected',
        metrics: null,
        reason: 'training_constraints',
      },
    ],
  };
  render(
    <ExperimentResults
      report={{
        experiment_id: 'sample',
        currency: 'USD',
        compounded_net_return: null,
        compounded_benchmark_return: null,
        proposed_threshold: null,
        scenarios: ['base'],
        folds: [
          fold,
          {
            ...fold,
            validation_opened_at: '2025-01-03T00:00:00Z',
            validation_closed_at: '2025-01-04T00:00:00Z',
            window: { validation: { start: 20, stop: 30 } },
          },
        ],
      }}
    />,
  );
  expect(screen.getByText('No validation')).toBeVisible();
  expect(screen.getByText('Window 1 / 2')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: /^2 ·/ }));
  expect(screen.getByText('Window 2 / 2')).toBeVisible();
  expect(
    screen.getByText('No candidate passed training. Validation skipped.'),
  ).toBeVisible();
  fireEvent.click(screen.getByText('Compare windows'));
  expect(
    screen.getAllByText('No candidate qualified in training.'),
  ).toHaveLength(2);
});

test('distinguishes changing winners from the last proposal', async () => {
  const folds = ['10', '20', '10'].map((selected, index) => ({
    selected,
    validation_opened_at: '2025-01-02T00:00:00Z',
    validation_closed_at: '2025-01-03T00:00:00Z',
    window: { validation: { start: 10 * index, stop: 10 * (index + 1) } },
    validation: [],
    trials: [],
  }));
  render(
    <ExperimentResults
      report={{
        experiment_id: 'alternating',
        currency: 'USD',
        compounded_net_return: '0.04',
        compounded_benchmark_return: '0.01',
        proposed_threshold: '10',
        scenarios: ['base'],
        folds,
      }}
    />,
  );
  expect(screen.getByText('Walk-forward return')).toBeVisible();
  expect(screen.getByText(/Distinct training winners/)).toHaveTextContent(
    'Last winner selected in 2 / 3 windows',
  );
  expect(
    screen.getByRole('button', { name: 'Backtest fixed parameters' }),
  ).toBeVisible();
  const previous = global.fetch;
  try {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ id: 'fixed', status: 'queued', error_code: null }),
    });
    fireEvent.click(
      screen.getByRole('button', { name: 'Backtest fixed parameters' }),
    );
    await waitFor(() => expect(mockPush).toHaveBeenCalledWith('/?run=fixed'));
    expect(global.fetch).toHaveBeenCalledWith(
      '/api/research/experiments/alternating/replay',
      { method: 'POST' },
    );
  } finally {
    global.fetch = previous;
  }
});

test('compares marked and estimated sale returns without charging a flat strategy', () => {
  const terminal = {
    version: 1 as const,
    closed_trades: 1,
    quantity: '0',
    mark: '90',
    exit_cost: '0',
    liquidation_return: '0.02',
  };
  const metrics = {
    terminal,
    net_return: '0.02',
    max_drawdown: '0',
    exposure: '0.5',
    turnover: '1',
    total_cost: '2',
    fills: 2,
  };
  const strategy = {
    id: 'a',
    threshold: '100',
    status: 'completed',
    reason: null,
    metrics,
  };
  const benchmark = {
    ...strategy,
    id: 'b',
    threshold: null,
    metrics: {
      ...metrics,
      net_return: '-0.04',
      fills: 1,
      terminal: {
        ...terminal,
        closed_trades: 0,
        quantity: '2',
        exit_cost: '1.18',
        liquidation_return: '-0.04118',
      },
    },
  };
  const fold: Fold = {
    selected: '100',
    validation_opened_at: '2025-01-02T00:00:00Z',
    validation_closed_at: '2025-01-03T00:00:00Z',
    window: { validation: { start: 10, stop: 20 } },
    trials: [strategy],
    validation: [{ scenario: 'base', strategy, benchmark }],
  };
  render(
    <ExperimentResults
      report={{
        experiment_id: 'sample',
        currency: 'EUR',
        compounded_net_return: '0.02',
        compounded_benchmark_return: '-0.04',
        proposed_threshold: null,
        scenarios: ['base'],
        folds: [fold],
      }}
    />,
  );
  const title = 'Estimated sale at each window end';
  fireEvent.click(screen.getByText(title));
  const table = screen.getByRole('region', { name: title });
  expect(table).toHaveTextContent('1.18 EUR');
  expect(table).toHaveTextContent('-4.118%');
  expect(table).toHaveTextContent('2%2%0 EUR');
});

test('opens a failed validation on a later page with its cost scenario', () => {
  const trial = {
    id: 'a',
    threshold: '10',
    status: 'completed',
    reason: null,
    metrics: {
      fills: 2,
      net_return: '0',
      max_drawdown: '0',
      exposure: '0',
      turnover: '1',
      total_cost: '1',
    },
  };
  const scenarios = ['base', 'double_costs'];
  const folds = Array.from({ length: 9 }, (_, i) => ({
    validation_opened_at: '2025-01-02T00:00:00Z',
    validation_closed_at: '2025-01-03T00:00:00Z',
    window: { validation: { start: 10 * i, stop: 10 * (i + 1) } },
    selected: '10',
    trials: [trial],
    validation: scenarios.map((scenario) => ({
      scenario,
      strategy: trial,
      benchmark: trial,
    })),
  }));
  const issue = {
    code: 'fills' as const,
    actual: 2,
    limit: 4,
    scenario: 'double_costs',
    block_length: null,
    upper_95: null,
  };
  render(
    <ExperimentResults
      report={{
        experiment_id: 'coverage',
        currency: 'USD',
        proposed_threshold: null,
        compounded_net_return: '0',
        compounded_benchmark_return: '0',
        scenarios,
        folds,
        decision: {
          version: 1,
          failures: [],
          windows: folds.map((_, i) => ({
            window: i + 1,
            training: {},
            validation: { base: [], double_costs: i === 8 ? [issue] : [] },
          })),
        },
      }}
    />,
  );
  fireEvent.change(screen.getByLabelText('Review failed checks'), {
    target: { value: '0' },
  });
  expect(screen.getByText('Validation failed')).toBeVisible();
  const details = screen.getAllByText('Row metrics')[0];
  fireEvent.click(details);
  expect(details.closest('details')).toHaveAttribute('open');
  fireEvent.click(screen.getByLabelText('Full tables'));
  expect(screen.queryByText('Row metrics')).toBeNull();
  expect(screen.getByText('Window 9 / 9')).toBeVisible();
  expect(screen.getByLabelText('Chart costs')).toHaveValue('double_costs');
  expect(screen.getByRole('status', { name: 'Reason' })).toHaveTextContent(
    'Fills 2 < 4',
  );
});
