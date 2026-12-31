import {
  formatDecision,
  conclusion,
  trainingDecision,
  validationReason,
} from './decisions';
import {
  readReport,
  type Failure,
  type Trial,
  type Fold,
  type ExperimentReport,
} from './contract';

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

function issue(
  code: Failure['code'],
  actual: Failure['actual'],
  limit: Failure['limit'],
): Failure {
  return {
    code,
    actual,
    limit,
    scenario: null,
    block_length: null,
    upper_95: null,
  };
}
const checks = {
  window: 1,
  training: {
    b: [
      issue('fills', 7, 8),
      issue('drawdown', '0.21', '0.20'),
      issue('orders', 2, 0),
    ],
  },
  validation: { base: [issue('return', '0', 0)] },
};
const decision = {
  version: 1 as const,
  windows: [checks],
  failures: [{ ...issue('excess', '0.02', '0.02'), scenario: 'base' }],
};

test('displays the engine decisions without comparing rounded metrics', () => {
  expect(trainingDecision(winner, fold, checks, t)[0]).toBe('Selected');
  expect(
    trainingDecision({ ...winner, id: 'c', threshold: '12' }, fold, checks, t),
  ).toEqual(['Eligible', 'Lower net return']);
  expect(
    trainingDecision(
      {
        ...winner,
        id: 'b',
        status: 'rejected',
        reason: 'training_constraints',
      },
      fold,
      checks,
      t,
    )[1],
  ).toBe('Fills 7 < 8 · Drawdown 21% > 20% · Rejected orders · 2');
  expect(validationReason(checks.validation.base, false, t)).toBe(
    'Net return 0% ≤ 0%',
  );
  expect(
    validationReason(
      [issue('drawdown', '0.10000000000000001', '0.1')],
      false,
      t,
    ),
  ).toBe('Drawdown 10.000000000000001% > 10%');
  expect(conclusion({ ...report, decision }, t)).toContain('Window 1 · base');
  expect(conclusion({ ...report, decision }, t)).toContain(
    'Did not beat buy and hold',
  );
  expect(conclusion({ ...report, proposed_threshold: '10' }, t)).toContain(
    'independent testing',
  );
});

test('shows aggregate limits and the failing scenario interval', () => {
  expect(validationReason([], true, t)).toBe('Local checks passed');
  const failures = [
    issue('fills', 8, 15),
    {
      ...issue('lower', '0.01', '0.01'),
      upper_95: '0.03',
      scenario: 'double_costs',
      block_length: 3,
    },
  ];
  const summary = conclusion(
    { ...report, decision: { ...decision, failures } },
    t,
  );
  expect(summary).toContain('Fills 8 < 15');
  expect(summary).toContain(
    'double_costs · 95% interval · Block length 3 · [1%, 3%] · Required lower bound > 1%',
  );
});

test('reads legacy reports and rejects incomplete or malformed decisions', () => {
  const raw = { ...report, schema_version: 1 };
  expect(conclusion(readReport(raw), t)).toContain('predates');
  expect(readReport({ ...raw, decision }).decision).toEqual(decision);
  for (const invalid of [
    { windows: [] },
    { version: 2 },
    { failures: [issue('lower', '0', '0')] },
    { windows: [{ ...checks, validation: {} }] },
  ]) {
    expect(() =>
      readReport({ ...raw, decision: { ...decision, ...invalid } }),
    ).toThrow('invalid experiment report');
  }
});

test('keeps strict comparisons meaningful when localizing precise percentages', () => {
  expect(
    formatDecision('Return -17.4448191465408766486837379944% ≤ 0%', 'es'),
  ).toBe('Return -17,4448 % ≤ 0 %');
  expect(formatDecision('10.000000000000001% > 10%', 'es')).toBe(
    '10,000000000000001 % > 10 %',
  );
  expect(formatDecision('0.00000001%', 'en')).toBe('0.00000001%');
});
