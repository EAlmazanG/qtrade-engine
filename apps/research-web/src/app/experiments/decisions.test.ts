import { conclusion, trainingDecision, validationReason } from './decisions';
import type { Trial, Fold, ExperimentReport } from './contract';

const t = (value: string) => value;
const rules = { minimum_fills: 8, maximum_drawdown: '0.20' };
const metrics = {
  fills: 8,
  rejected_orders: 0,
  max_drawdown: '0.20',
  net_return: '0.02',
  total_cost: '1',
  exposure: '0.5',
  turnover: '1',
};
const winner: Trial = {
  id: 'a',
  threshold: '10',
  metrics,
  status: 'completed',
  reason: null,
};
const fold: Fold = {
  window: { validation: { start: 10, stop: 20 } },
  validation_opened_at: '',
  validation_closed_at: '',
  trials: [winner],
  selected: '10',
  validation: [{ scenario: 'base', strategy: winner, benchmark: winner }],
};
const report: ExperimentReport = {
  experiment_id: 'sample',
  currency: 'USD',
  scenarios: ['base'],
  rules,
  folds: [fold],
  compounded_net_return: '0.02',
  compounded_benchmark_return: '0.02',
  proposed_threshold: null,
};
test('distinguishes training rank, hard constraints and validation failure', () => {
  expect(trainingDecision(winner, fold, rules, t)[0]).toBe('Selected');
  expect(
    trainingDecision(
      {
        ...winner,
        threshold: '11',
        metrics: { ...metrics, net_return: '0.01' },
      },
      fold,
      rules,
      t,
    ),
  ).toEqual(['Eligible', 'Lower net return']);
  const rejected = {
    ...winner,
    status: 'rejected',
    reason: 'training_constraints',
    metrics: { ...metrics, fills: 7, max_drawdown: '0.21', rejected_orders: 2 },
  };
  expect(trainingDecision(rejected, fold, rules, t)[1]).toBe(
    'Fills 7 < 8 · Drawdown 21% > 20% · Rejected orders · 2',
  );
  expect(
    validationReason(
      { ...winner, metrics: { ...metrics, net_return: '0' } },
      winner,
      rules,
      t,
    ),
  ).toBe('Net return must be positive');
  expect(conclusion(report, t)).toBe('Did not beat buy and hold');
  expect(
    conclusion(
      { ...report, proposed_threshold: '10', compounded_net_return: '0.03' },
      t,
    ),
  ).toContain('independent testing');
});
test('checks aggregate minimums across windows instead of per window', () => {
  const aggregate = { ...rules, aggregate: { folds: 2, fills: 15, wins: 1 } };
  expect(validationReason(winner, winner, aggregate, t)).toBe(
    'Local checks passed',
  );
  expect(conclusion({ ...report, rules: aggregate }, t)).toContain(
    'Fills 8 < 15',
  );
});
