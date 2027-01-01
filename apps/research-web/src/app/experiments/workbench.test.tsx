import { fireEvent, render, screen } from '@testing-library/react';

import { LocaleProvider, useLocale } from '../locale';
import messages from '../es.json';
import { ExperimentWorkbench } from './workbench';

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: jest.fn() }),
}));

const datasetId = 'a'.repeat(64);
const experimentId = 'b'.repeat(64);
const jobPath = '/api/research/experiments/' + experimentId;
const mockFetch = jest.fn();
const job = {
  id: experimentId,
  status: 'completed',
  completed_replays: 28,
  planned_replays: 28,
  error_code: null,
};
const catalog = {
  items: [
    {
      id: datasetId,
      instrument: 'BTC/EUR',
      source_format: 'kraken-ohlcvt',
      candle_count: 36,
      first_opened_at: '2026-01-01T00:00:00Z',
      last_closed_at: '2026-01-02T12:00:00Z',
    },
  ],
  next_cursor: null,
};

beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
    this.dispatchEvent(new Event('close'));
  };
});
beforeEach(() => {
  global.fetch = async (input, init) => {
    if (String(input).includes('/fee-profiles?'))
      return {
        ok: true,
        json: async () => [
          {
            id: 'd'.repeat(64),
            market: 'spot-EUR',
            name: 'Kraken Pro · Taker · $0+ · 0.8%',
            source: 'https://example.com',
            costs: { commission_bps: '80', minimum_fee: '0' },
          },
        ],
      } as Response;
    return init ? mockFetch(input, init) : mockFetch(input);
  };
  mockFetch.mockReset();
  window.history.replaceState(null, '', '/experiments');
});

test('submits a batch and compares its persisted result', async () => {
  mockFetch.mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => {
      if (url.endsWith('/datasets')) return catalog;
      if (url.endsWith('/experiments')) return { ...job, items: [] };
      if (url === jobPath) return job;
      return {
        schema_version: 1,
        experiment_id: experimentId,
        compounded_net_return: '0.02',
        compounded_benchmark_return: '-0.01',
        proposed_threshold: '100',
        folds: [],
      };
    },
  }));
  render(<ExperimentWorkbench initialId="" />);
  expect(await screen.findByLabelText('Stored symbol')).toHaveValue('BTC/EUR');
  fireEvent.click(screen.getByRole('button', { name: 'Run experiment' }));
  expect(
    await screen.findByRole('heading', { name: 'Experiment report' }),
  ).toBeVisible();
  expect(screen.getByText('2%')).toBeVisible();
  expect(screen.getByText('-1%')).toBeVisible();
  expect(window.location.search).toBe('?experiment=' + experimentId);
  expect(screen.getByRole('link', { name: 'Download JSON' })).toHaveAttribute(
    'href',
    jobPath + '/report',
  );
});

test('cancels a running batch and renders its terminal status', async () => {
  let status = 'running';
  mockFetch.mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => {
      if (url.endsWith('/datasets')) return catalog;
      if (url.endsWith('/experiments')) return { items: [] };
      if (url.endsWith('/cancel')) status = 'cancelled';
      if (url.endsWith('/retry')) status = 'queued';
      return { ...job, status, completed_replays: 1 };
    },
  }));
  render(<ExperimentWorkbench initialId={experimentId} />);
  fireEvent.click(
    await screen.findByRole('button', { name: 'Cancel experiment' }),
  );
  expect(
    await screen.findByText('cancelled · 1 of 28 planned replays'),
  ).toBeVisible();
  expect(
    screen.queryByRole('button', { name: 'Cancel experiment' }),
  ).toBeNull();
  fireEvent.click(await screen.findByText('Retry experiment'));
  expect(await screen.findByText('Cancel experiment')).toBeVisible();
});

test('shows paired return uncertainty for the selected cost scenario', async () => {
  const path = jobPath + '/report/uncertainty?scenario=double_costs&searches=3';
  mockFetch.mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => {
      if (url.endsWith('/datasets')) return catalog;
      if (url.endsWith('/experiments')) return { items: [] };
      if (url === jobPath) return job;
      if (url === path) {
        return {
          schema_version: 1,
          method: 'paired-moving-block-bootstrap-v1',
          experiment_id: experimentId,
          scenario: 'double_costs',
          fold_count: 15,
          paired_fold_count: 15,
          family_size: 6,
          selection: {
            method: 'paired-centered-block-bonferroni-v1',
            adjusted_p_value: '0.3',
            mean_without_best_fold: '-0.022',
            robust: false,
          },
          mean_net_excess_return: '-0.018',
          interval_unavailable_reason: null,
          intervals: [{ block_length: 2, lower_95: '-0.03', upper_95: '0.01' }],
        };
      }
      return {
        schema_version: 1,
        experiment_id: experimentId,
        identity: { specification: { stress: [{ name: 'double_costs' }] } },
        compounded_net_return: '-0.02',
        compounded_benchmark_return: '0.01',
        proposed_threshold: null,
        folds: [],
      };
    },
  }));
  render(<ExperimentWorkbench initialId={experimentId} />);
  const scenario = await screen.findByRole('combobox', {
    name: 'Cost scenario',
  });
  fireEvent.change(scenario, { target: { value: 'double_costs' } });
  const studies = screen.getByLabelText('Studies compared');
  fireEvent.change(studies, { target: { value: '0' } });
  expect(
    screen.getByRole('button', { name: 'Estimate uncertainty' }),
  ).toBeDisabled();
  fireEvent.change(studies, { target: { value: '3' } });
  fireEvent.click(screen.getByRole('button', { name: 'Estimate uncertainty' }));
  expect(
    await screen.findByText(/Mean net excess return -1.8 pp/),
  ).toBeVisible();
  expect(screen.getByText('Sensitivity checks failed')).toBeVisible();
  expect(screen.getByText(/6 comparisons/)).toBeVisible();
  expect(screen.getByRole('cell', { name: '-3 pp' })).toBeVisible();
  expect(screen.getByRole('cell', { name: '1 pp' })).toBeVisible();
  expect(mockFetch).toHaveBeenCalledWith(
    path,
    expect.objectContaining({ signal: expect.anything() }),
  );
  fireEvent.change(scenario, { target: { value: 'base' } });
  expect(screen.queryByText(/Mean net excess return/)).toBeNull();
});

test('loads a moving average configuration and displays the proposed periods', async () => {
  mockFetch.mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => {
      if (url.endsWith('/datasets')) return catalog;
      if (url.endsWith('/experiments')) return { ...job, items: [] };
      if (url === jobPath) return job;
      return {
        schema_version: 1,
        experiment_id: experimentId,
        compounded_net_return: '0.02',
        compounded_benchmark_return: '-0.01',
        proposed_threshold: null,
        proposed_periods: { fast_period: 2, slow_period: 4 },
        folds: [],
      };
    },
  }));
  render(<ExperimentWorkbench initialId="" />);
  expect(await screen.findByLabelText('Stored symbol')).toHaveValue('BTC/EUR');
  fireEvent.click(screen.getByRole('button', { name: 'Moving average' }));
  await screen.findByText('Kraken Pro · Taker · $0+ · 0.8%');
  fireEvent.change(screen.getByLabelText('Fee profile'), {
    target: { value: 'public:Kraken Pro · Taker · $0+ · 0.8%' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'JSON' }));
  const editor = screen.getByRole('textbox', {
    name: 'Experiment configuration (JSON)',
  });
  expect((editor as HTMLTextAreaElement).value).toContain('"period_grid"');
  expect(JSON.parse((editor as HTMLTextAreaElement).value)).toMatchObject({
    period_grid: [
      { fast_period: 2, slow_period: 4 },
      { fast_period: 3, slow_period: 6 },
    ],
    parameters: {
      costs: { commission_bps: '80', spread_bps: '100', slippage_bps: '50' },
    },
  });
  fireEvent.click(screen.getByText('Cancel'));
  fireEvent.click(screen.getByRole('button', { name: 'Run experiment' }));
  expect(await screen.findByText('Proposed periods')).toBeVisible();
  expect(screen.getByText('2 / 4')).toBeVisible();
  const post = mockFetch.mock.calls.find(
    ([url, opts]) => url.endsWith('/experiments') && opts?.method === 'POST',
  );
  const sent = JSON.parse(post![1].body);
  expect(sent.fee_profile).toMatchObject({
    id: 'd'.repeat(64),
    spread_bps: '100',
    slippage_bps: '50',
  });
  expect(sent.configuration.parameters.costs).toBeUndefined();
});

test('keeps the window preview and submission configuration in sync', async () => {
  mockFetch.mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => (url.endsWith('/datasets') ? catalog : { items: [] }),
  }));
  render(<ExperimentWorkbench initialId="" />);
  const training = await screen.findByLabelText('Training');
  expect(
    screen.getByText('4 complete windows · 24 validation bars'),
  ).toBeVisible();
  const draft = screen.getByRole('region', { name: 'Current experiment' });
  expect(draft).toHaveTextContent('Draft');
  expect(draft).toHaveTextContent('Planned simulations28');
  expect(draft).toHaveTextContent('Order quantity 2 BTC');
  fireEvent.change(training, { target: { value: '18' } });
  expect(draft).toHaveTextContent('Planned simulations21');
  expect(
    screen.getByText('3 complete windows · 18 validation bars'),
  ).toBeVisible();
  expect(
    screen.getByLabelText<HTMLTextAreaElement>(
      'Experiment configuration (JSON)',
      { selector: 'textarea' },
    ).value,
  ).toContain('"training_bars": 18');
});

test('edits sizing and candidate pairs without replacing the validation window', async () => {
  mockFetch.mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => (url.endsWith('/datasets') ? catalog : { items: [] }),
  }));
  render(<ExperimentWorkbench initialId="" />);
  const slider = await screen.findByRole('slider', { name: 'Training slider' });
  fireEvent.change(slider, { target: { value: '16' } });
  fireEvent.click(screen.getByRole('button', { name: '5k' }));
  fireEvent.click(screen.getByRole('button', { name: 'Moving average' }));
  fireEvent.click(screen.getByRole('button', { name: '+ Add' }));
  fireEvent.change(screen.getByLabelText('slow period 3'), {
    target: { value: '5' },
  });
  const editor = screen.getByLabelText<HTMLTextAreaElement>(
    'Experiment configuration (JSON)',
    { selector: 'textarea' },
  );
  expect(JSON.parse(editor.value)).toMatchObject({
    windows: { training_bars: 16, warmup_bars: 5 },
    parameters: { initial_cash: '5000' },
    period_grid: [
      { fast_period: 2, slow_period: 4 },
      { fast_period: 3, slow_period: 6 },
      { fast_period: 1, slow_period: 5 },
    ],
  });
});

function LanguageSwitch() {
  const { language, change } = useLocale();
  return (
    <button onClick={() => change(language === 'en' ? 'es' : 'en')}>
      Switch language
    </button>
  );
}

test('keeps experiment costs and selection rules when changing language and switching views', async () => {
  mockFetch.mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => (url.endsWith('/datasets') ? catalog : { items: [] }),
  }));
  render(
    <LocaleProvider>
      <LanguageSwitch />
      <ExperimentWorkbench initialId="" />
    </LocaleProvider>,
  );
  const commission = await screen.findByLabelText('Commission bps');
  fireEvent.change(commission, { target: { value: '19' } });
  fireEvent.change(screen.getByLabelText('Minimum fills'), {
    target: { value: '4' },
  });
  const drawdown = screen.getByLabelText('Maximum drawdown %');
  expect(drawdown).toHaveValue('20');
  fireEvent.change(drawdown, { target: { value: '12,5' } });
  fireEvent.blur(drawdown);
  expect(drawdown).toHaveValue('12.5');
  const toggle = screen.getByText('Switch language');
  fireEvent.click(toggle);
  expect(screen.getByText(messages['Run experiment'])).toBeVisible();
  expect(document.documentElement.lang).toBe('es');
  expect(localStorage.getItem('qtrade-language')).toBe('es');
  fireEvent.click(screen.getByText(messages['Experiment history']));
  expect(screen.queryByText(messages['Run experiment'])).toBeNull();
  fireEvent.click(screen.getByText(messages['+ New experiment']));
  await screen.findByText('Kraken Pro · Taker · $0+ · 0.8%');
  fireEvent.click(toggle);
  fireEvent.click(screen.getByRole('button', { name: 'JSON' }));
  const config = screen.getByLabelText<HTMLTextAreaElement>(
    'Experiment configuration (JSON)',
    { selector: 'textarea' },
  );
  expect(JSON.parse(config.value)).toMatchObject({
    parameters: { costs: { commission_bps: '19' } },
    rules: { minimum_fills: 4, maximum_drawdown: '0.125' },
  });
});

test('previews work and adjusts the draft budget explicitly', async () => {
  mockFetch.mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => (url.endsWith('/datasets') ? catalog : { items: [] }),
  }));
  render(<ExperimentWorkbench initialId="" />);
  await screen.findByText('4 complete windows · 24 validation bars');
  fireEvent.click(screen.getByText('Edit limits'));
  fireEvent.change(screen.getByLabelText('Bar limit'), {
    target: { value: '100' },
  });
  expect(screen.getByRole('alert')).toHaveTextContent(
    '240 bars · Current limit 100',
  );
  expect(screen.getByText('Run experiment')).toBeDisabled();
  expect(screen.getByText('Run experiment')).toHaveAccessibleDescription(
    'Required for this experiment 240 bars · Current limit 100',
  );
  fireEvent.click(screen.getByText('Raise limit to 240 bars'));
  expect(screen.getByText('Run experiment')).toBeEnabled();
  expect(screen.getByLabelText('Bar limit')).toHaveValue(240);
  expect(screen.getByLabelText('Replay limit')).toHaveValue(100);
  fireEvent.change(screen.getByLabelText('Replay limit'), {
    target: { value: '10' },
  });
  fireEvent.change(screen.getByLabelText('Bar limit'), {
    target: { value: '50' },
  });
  fireEvent.click(
    screen.getByRole('button', {
      name: 'Raise limits to 28 simulations and 240 bars',
    }),
  );
  expect(screen.getByLabelText('Replay limit')).toHaveValue(28);
  expect(screen.getByLabelText('Bar limit')).toHaveValue(240);
  expect(screen.queryByRole('alert')).toBeNull();
  expect(
    mockFetch.mock.calls.some(
      ([url, init]) => url.endsWith('/experiments') && init?.method === 'POST',
    ),
  ).toBe(false);
  fireEvent.click(screen.getByText('+ Scenario'));
  expect(screen.getByLabelText('Cost multiplier 2')).toHaveValue('3');
  fireEvent.change(screen.getByLabelText('Cost multiplier 2'), {
    target: { value: '2' },
  });
  expect(screen.getByText(/Some scenarios repeat/)).toBeVisible();
  fireEvent.change(screen.getByLabelText('Stress type 2'), {
    target: { value: 'spread' },
  });
  expect(screen.queryByText(/Some scenarios repeat/)).toBeNull();
  expect(screen.getByLabelText('Additional bps 2')).toHaveValue('5');
  fireEvent.change(screen.getByLabelText('Stress type 1'), {
    target: { value: 'slippage' },
  });
  fireEvent.change(screen.getByLabelText('Additional bps 1'), {
    target: { value: '2,5' },
  });
  expect(screen.getByText(/Some scenarios repeat/)).toBeVisible();
  fireEvent.change(screen.getByLabelText('Validation policy'), {
    target: { value: 'aggregate' },
  });
  expect(screen.getByLabelText('Minimum validation windows')).toHaveValue('2');
});

test('isolates JSON changes until applied and rejects invalid drafts', async () => {
  mockFetch.mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => (url.endsWith('/datasets') ? catalog : { items: [] }),
  }));
  render(<ExperimentWorkbench initialId="" />);
  const open = await screen.findByRole('button', { name: 'JSON' });
  fireEvent.click(open);
  const editor = screen.getByLabelText<HTMLTextAreaElement>(
    'Experiment configuration (JSON)',
    { selector: 'textarea' },
  );
  const config = JSON.parse(editor.value);
  fireEvent.change(editor, { target: { value: '{' } });
  expect(screen.getByText('Apply changes')).toBeDisabled();
  fireEvent.click(screen.getByText('Cancel'));
  fireEvent.click(open);
  expect(JSON.parse(editor.value)).toEqual(config);
  config.windows.training_bars = 18;
  fireEvent.change(editor, { target: { value: JSON.stringify(config) } });
  fireEvent.click(screen.getByText('Format JSON'));
  fireEvent.click(screen.getByText('Apply changes'));
  expect(screen.getByLabelText('Training')).toHaveValue('18');
  expect(
    screen.getByText('3 complete windows · 18 validation bars'),
  ).toBeVisible();
});

test('fits the selected history without changing the gap and shows both warm-up ranges', async () => {
  mockFetch.mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => (url.endsWith('/datasets') ? catalog : { items: [] }),
  }));
  render(<ExperimentWorkbench initialId="" />);
  fireEvent.change(await screen.findByLabelText('Warm-up'), {
    target: { value: '5' },
  });
  fireEvent.change(screen.getByLabelText('Gap'), { target: { value: '1' } });
  fireEvent.click(screen.getByRole('button', { name: '4 windows' }));
  expect(screen.getByLabelText('Training')).toHaveValue('10');
  expect(screen.getByLabelText('Validation')).toHaveValue('5');
  fireEvent.click(screen.getByRole('button', { name: 'Window 4' }));
  expect(screen.getByText('21–30')).toBeVisible();
  expect(screen.getByText('32–36')).toBeVisible();
  expect(screen.getByText(/16–20/)).toBeVisible();
  expect(screen.getByText(/27–31/)).toBeVisible();
  fireEvent.change(screen.getByLabelText('Validation policy'), {
    target: { value: 'interval' },
  });
  expect(screen.getByText(/Too few windows to pass/)).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: '12 windows' }));
  fireEvent.change(screen.getByLabelText('Inspect window'), {
    target: { value: '12' },
  });
  expect(screen.getByText('35–36')).toBeVisible();
  expect(screen.queryByText(/Too few windows to pass/)).toBeNull();
});

test('loads further experiment pages and retries the failed cursor without losing prior rows', async () => {
  const later = 'd'.repeat(64);
  const first = {
    ...job,
    dataset_id: datasetId,
    created_at: '2026-03-01T10:00:00Z',
  };
  let attempts = 0;
  mockFetch.mockImplementation(async (url: string) => {
    if (url.endsWith('/datasets'))
      return { ok: true, json: async () => catalog };
    if (url.endsWith('after=' + experimentId)) {
      if (++attempts === 1) throw Error('offline');
      return {
        ok: true,
        json: async () => ({
          items: [{ ...first, id: later }],
          next_cursor: null,
        }),
      };
    }
    return {
      ok: true,
      json: async () => ({ items: [first], next_cursor: experimentId }),
    };
  });
  render(<ExperimentWorkbench initialId="" />);
  fireEvent.click(screen.getByText('Experiment history'));
  fireEvent.click(await screen.findByText('Load more'));
  fireEvent.click(await screen.findByText('Retry'));
  expect(await screen.findByText(later.slice(0, 12))).toBeVisible();
  expect(screen.getByText(experimentId.slice(0, 12))).toBeVisible();
  expect(screen.getAllByText(/BTC\/EUR/)).toHaveLength(2);
  expect(screen.queryByText('Load more')).toBeNull();
});

test('distinguishes replay counts from validation and checks a single report on demand', async () => {
  mockFetch.mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => {
      if (url.endsWith('/datasets')) return catalog;
      if (url.endsWith('/experiments'))
        return {
          items: [
            {
              ...job,
              dataset_id: datasetId,
              completed_replays: 12,
              planned_replays: 36,
            },
          ],
          next_cursor: null,
        };
      return {
        schema_version: 1,
        experiment_id: experimentId,
        compounded_net_return: null,
        compounded_benchmark_return: null,
        proposed_threshold: null,
        folds: [
          {
            validation_opened_at: '2025-01-02',
            validation_closed_at: '2025-01-03',
            window: { validation: { start: 10, stop: 20 } },
            selected: null,
            validation: [],
            trials: [],
          },
        ],
      };
    },
  }));
  render(<ExperimentWorkbench initialId="" />);
  fireEvent.click(screen.getByText('Experiment history'));
  expect(window.location.search).toBe('?view=history');
  expect(await screen.findByText(/24 skipped/)).toBeVisible();
  const reads = () =>
    mockFetch.mock.calls.filter(([url]) => url.endsWith('/report'));
  expect(reads()).toHaveLength(0);
  fireEvent.click(screen.getByRole('button', { name: /Check validation/ }));
  expect(await screen.findByText('No validation')).toBeVisible();
  expect(reads()).toHaveLength(1);
});

test('keeps unsent candidate edits when switching strategy on the same market', async () => {
  mockFetch.mockResolvedValue({ ok: true, json: async () => catalog });
  render(<ExperimentWorkbench initialId="" />);
  await screen.findByLabelText('Base timeframe');
  fireEvent.change(screen.getByLabelText('Threshold 1'), {
    target: { value: '127' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Moving average' }));
  expect(screen.queryByLabelText('Threshold 1')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Threshold' }));
  expect(screen.getByLabelText('Threshold 1')).toHaveValue('127');
});
