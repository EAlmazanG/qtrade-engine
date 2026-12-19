import { fireEvent, render, screen } from '@testing-library/react';
import { ExperimentResults } from './results';
import type { Fold } from './contract';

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
