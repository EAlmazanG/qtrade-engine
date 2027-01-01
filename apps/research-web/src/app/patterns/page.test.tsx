import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import Patterns from './page';
import { RobustResults } from './robust-view';
import { assets, type Asset } from './robustness';
import { Capacity } from './capacity';
import {
  job,
  studyStatus,
  report,
  toBasisPoints,
  costPercent,
} from './contract';

const id = 'a'.repeat(64);
const dataset = {
  id,
  instrument: 'TEST',
  first_opened_at: '2020-01-01',
  last_closed_at: '2021-01-01',
  candle_count: 9000,
};
const row = {
  pattern: 'doji',
  horizon: 5,
  status: 'insufficient',
  occurrences: 15,
  pairs: 11,
  blocks: 4,
  positive_blocks: 2,
  censored: 1,
  hit_rate: 0.6,
  mean_net_bps: 2,
  median_net_bps: 1,
  control_bps: 3,
  excess_bps: -1,
  adjusted_p: null,
  favorable_bps: 50,
  adverse_bps: -70,
};
const data = {
  id,
  config: {
    instrument: 'TEST',
    first: '2020-01-01',
    last: '2021-01-01',
    bars: 9000,
    cost_bps: '8',
    studies: 1,
  },
  family_size: 316,
  results: [row],
};
beforeEach(() => {
  window.scrollTo = jest.fn();
  window.history.replaceState(null, '', '/patterns');
});

test('opens a completed study, filters rows and inspects matched observations', async () => {
  const fetchMock = jest
    .fn()
    .mockImplementation(async (url: string, opts?: RequestInit) => ({
      ok: true,
      json: async () =>
        url.endsWith('catalog')
          ? { events: ['doji', 'pin_bar'] }
          : url.includes('datasets')
            ? { items: [dataset], next_cursor: null }
            : url.endsWith('report')
              ? data
              : opts?.method === 'POST'
                ? {
                    id,
                    dataset_id: id,
                    status: 'completed',
                    created_at: '2022-01-01',
                  }
                : [],
    }));
  global.fetch = fetchMock;
  render(<Patterns />);
  const cost = await screen.findByLabelText('Total cost per trade (%)');
  expect(screen.getByText('Analyze patterns')).toBeDisabled();
  const preview = screen.getByRole('complementary', {
    name: 'What will be tested?',
  });
  expect(preview).toHaveTextContent('1, 5, 10, and 20 hourly bars');
  expect(preview).toHaveTextContent('Enter total cost');
  fireEvent.click(screen.getByText('Enter total cost'));
  expect(cost).toHaveFocus();
  expect(screen.getByLabelText('Research plan')).toHaveAccessibleDescription(
    'Count previous tests yourself. This study adds one attempt.',
  );
  fireEvent.change(cost, { target: { value: '0' } });
  expect(screen.getByText('Analyze patterns')).toBeEnabled();
  fireEvent.change(cost, { target: { value: '0,08' } });
  expect(preview).toHaveTextContent('Total cost per trade · 0.08 %');
  fireEvent.click(screen.getByText(/Included patterns/));
  const search = screen.getByLabelText('Find in list');
  fireEvent.change(search, { target: { value: 'BÁR pin' } });
  expect(screen.getByText('pin bar')).toBeVisible();
  expect(screen.queryByText('doji')).toBeNull();
  expect(fireEvent.keyDown(search, { key: 'Enter' })).toBe(false);
  fireEvent.click(screen.getByText('Combine'));
  fireEvent.click(screen.getByRole('button', { name: 'doji' }));
  expect(
    (screen.getByText('Analyze patterns') as HTMLButtonElement).disabled,
  ).toBe(true);
  fireEvent.click(screen.getByText('Scan all patterns'));
  fireEvent.click(screen.getByRole('button', { name: /Study history/ }));
  expect(window.location.search).toContain('view=history');
  expect(screen.queryByRole('button', { name: 'Analyze patterns' })).toBeNull();
  expect(
    screen.getByRole('button', { name: 'Study history', current: 'page' }),
  ).toBeTruthy();
  fireEvent.click(screen.getByText('+ New study'));
  expect(
    screen.getByRole('button', { name: '+ New study', current: 'page' }),
  ).toBeTruthy();
  expect(
    (screen.getByLabelText('Total cost per trade (%)') as HTMLInputElement)
      .value,
  ).toBe('0,08');
  fireEvent.click(screen.getByText('Analyze patterns'));
  const post = fetchMock.mock.calls.find(
    ([url, opts]) => url.endsWith('/patterns') && opts?.method === 'POST',
  );
  expect(JSON.parse(post![1].body)).toMatchObject({
    combination: [],
    cost_bps: '8',
    studies: 1,
  });
  const button = await screen.findByRole('button', { name: 'doji' });
  button.focus();
  expect(document.activeElement).toBe(button);
  fireEvent.click(button);
  await waitFor(() => expect(screen.getByText(/positive blocks/)).toBeTruthy());
  fireEvent.change(screen.getByLabelText('Find pattern'), {
    target: { value: 'ema' },
  });
  expect(screen.getByText('No matching patterns')).toBeTruthy();
  expect(screen.getByText(/Download JSON/).getAttribute('href')).toBe(
    '/api/research/patterns/' + id + '/report',
  );
});
test('rejects malformed effect values', () => {
  expect(() =>
    report({ ...data, results: [{ ...row, adjusted_p: '0.3' }] }),
  ).toThrow();
});

test('requires every control and positive net return before showing a candidate', async () => {
  const { Results } = await import('./results');
  const pattern = 'doji+high_volume';
  const rows = [1, 5].flatMap((horizon) =>
    ['none', 'doji', 'high_volume'].map((comparator) => ({
      ...row,
      pattern,
      horizon,
      comparator,
      status: horizon === 1 && comparator === 'doji' ? 'negative' : 'positive',
      adjusted_p: 0.01,
    })),
  );
  const reuse = jest.fn();
  render(
    <Results
      datasetId={id}
      data={{
        ...data,
        config: { ...data.config, combination: ['doji', 'high_volume'] },
        results: rows,
      }}
      id={id}
      reuse={reuse}
    />,
  );
  fireEvent.click(screen.getByText('Candidates · 1'));
  expect(screen.queryByRole('button', { name: /doji · 1h · 1 ·/ })).toBeNull();
  expect(screen.getByRole('button', { name: /doji · 1h · 5 ·/ })).toBeTruthy();
  fireEvent.click(screen.getByText(/Refine combination/));
  expect(reuse).toHaveBeenCalledWith(['doji', 'high_volume']);
});

test('repeats an event on a higher frame and adds a persistent state', async () => {
  const fetchMock = jest
    .fn()
    .mockImplementation(async (url: string, opts?: RequestInit) => ({
      ok: true,
      json: async () =>
        url.endsWith('catalog')
          ? {
              events: ['doji'],
              states: ['trend_up'],
              frames: { hourly: { base: 1, '4h': 4 } },
            }
          : url.includes('datasets')
            ? { items: [dataset], next_cursor: null }
            : opts?.method === 'POST'
              ? {
                  id,
                  dataset_id: id,
                  status: 'cancelled',
                  created_at: '2022-01-01',
                }
              : [],
    }));
  global.fetch = fetchMock;
  render(<Patterns />);
  fireEvent.click(await screen.findByText('Combine'));
  fireEvent.click(screen.getByRole('button', { name: 'doji' }));
  fireEvent.click(screen.getByLabelText('Repeat doji'));
  const frames = screen.getAllByLabelText('Timeframe');
  expect((frames[1] as HTMLSelectElement).value).toBe('4h');
  fireEvent.change(screen.getAllByLabelText('Window')[1], {
    target: { value: '3' },
  });
  fireEvent.change(screen.getAllByLabelText('Skip recent bars')[1], {
    target: { value: '1' },
  });
  fireEvent.click(screen.getByText('Scan all patterns'));
  expect(screen.queryByLabelText('Timeframe')).toBeNull();
  fireEvent.click(screen.getByText('Combine'));
  fireEvent.click(screen.getByText(/Add condition/));
  fireEvent.click(screen.getByText('Trend and context'));
  fireEvent.click(screen.getByRole('button', { name: 'trend up' }));
  fireEvent.change(screen.getAllByLabelText('Timeframe')[2], {
    target: { value: '4h' },
  });
  fireEvent.change(screen.getByLabelText('Previous attempts at this idea'), {
    target: { value: '3' },
  });
  fireEvent.change(screen.getByLabelText('Total cost per trade (%)'), {
    target: { value: '0.05' },
  });
  fireEvent.click(screen.getByText('Analyze patterns'));
  const post = fetchMock.mock.calls.find(
    ([url, opts]) => url.endsWith('/patterns') && opts?.method === 'POST',
  );
  expect(JSON.parse(post![1].body)).toMatchObject({
    cost_bps: '5',
    studies: 4,
  });
  expect(JSON.parse(post![1].body).combination).toEqual([
    'doji',
    'doji@4h:3:1',
    'trend_up@4h:1:0',
  ]);
  await screen.findByText('Review settings');
});

test('keeps the fixed cost precision and rejects invalid percentages', () => {
  expect(costPercent('30', 'es')).toBe('0,3');
  for (const bps of ['0', '0.0001', '29', '9999.9999'])
    expect(toBasisPoints(costPercent(bps, 'es'))).toBe(bps);
  for (const invalid of ['', '-1', '100', '1,2.3', '0.0000001'])
    expect(toBasisPoints(invalid)).toBeNull();
});

test('submits a bounded multi-asset study and blocks duplicate horizons', async () => {
  const other = { ...dataset, id: 'b'.repeat(64), instrument: 'SECOND' };
  const mock = jest
    .fn()
    .mockImplementation(async (url: string, opts?: RequestInit) => ({
      ok: true,
      json: async () =>
        url.endsWith('catalog')
          ? {
              events: ['doji'],
              horizons: [3, 7],
              robust_defaults: {
                horizons: [2, 12],
                all_frames: true,
                auto_pairs: false,
                stop: 100,
                target: 200,
                additional: [],
              },
              frames: { hourly: { base: 1, '4h': 4 } },
            }
          : url.includes('datasets')
            ? { items: [dataset, other], next_cursor: null }
            : opts?.method === 'POST'
              ? {
                  id,
                  dataset_id: id,
                  status: 'cancelled',
                  created_at: '2022-01-01',
                }
              : [],
    }));
  global.fetch = mock;
  render(<Patterns />);
  fireEvent.change(await screen.findByLabelText('Stored symbol'), {
    target: { value: 'TEST' },
  });
  fireEvent.keyDown(screen.getByLabelText('Stored symbol'), { key: 'Enter' });
  const preview = screen.getByRole('complementary', {
    name: 'What will be tested?',
  });
  expect(preview).toHaveTextContent('3 and 7 hourly bars');
  fireEvent.click(await screen.findByLabelText('Run robustness checks'));
  const horizons = screen.getByLabelText(/Horizons in original/);
  expect(horizons).toHaveValue('2, 12');
  expect(preview).toHaveTextContent('2 and 12 hourly bars');
  fireEvent.change(horizons, { target: { value: '5, 5' } });
  expect(screen.getByRole('alert').textContent).toMatch(/distinct horizons/);
  fireEvent.change(horizons, { target: { value: '50, 5' } });
  fireEvent.change(screen.getByLabelText('Total cost per trade (%)'), {
    target: { value: '0,1' },
  });
  fireEvent.click(screen.getByLabelText(/Explore up to/));
  fireEvent.click(screen.getByText(/Add asset · SECOND/));
  fireEvent.click(screen.getByLabelText('Set costs per asset'));
  expect(screen.getByText('Analyze patterns')).toBeDisabled();
  const extraCost = screen.getByLabelText(/Total cost per trade .*SECOND/);
  fireEvent.change(extraCost, { target: { value: '100' } });
  expect(screen.getByText('Analyze patterns')).toBeDisabled();
  fireEvent.change(extraCost, { target: { value: '0,201125' } });
  fireEvent.click(screen.getByText('Analyze patterns'));
  const post = mock.mock.calls.find(
    ([url, opts]) => url.endsWith('/patterns') && opts?.method === 'POST',
  );
  expect(JSON.parse(post![1].body)).toMatchObject({
    cost_bps: '10',
    additional_costs: { [other.id]: '20.1125' },
  });
  expect(JSON.parse(post![1].body).robustness).toEqual({
    all_frames: true,
    auto_pairs: true,
    horizons: [5, 50],
    stop: 100,
    target: 200,
    additional: [other.id],
  });
  await screen.findByText('Review settings');
});

test('rejects invalid robustness payloads', () => {
  expect(() => report({ ...data, assets: [{ reports: [{}] }] })).toThrow();
});

test('resolves a symbol and timeframe to the longest version and respects an explicit override', async () => {
  const minute = {
    ...dataset,
    instrument: 'ABC',
    id: 'b'.repeat(64),
    asset_type: 'stock',
    source_format: 'us-equity-session',
    timeframe: '1m',
  };
  const daily = {
    ...minute,
    id: 'c'.repeat(64),
    timeframe: '1d',
    source_format: 'pattern-daily',
  };
  const short = {
    ...daily,
    id: 'd'.repeat(64),
    candle_count: 50,
    first_opened_at: '2020-11-12',
  };
  const index = {
    ...daily,
    asset_type: 'index',
    instrument: '^XYZ',
    id: 'e'.repeat(64),
  };
  const mock = jest
    .fn()
    .mockImplementation(async (url: string, opts?: RequestInit) => ({
      ok: true,
      json: async () =>
        url.endsWith('catalog')
          ? { events: ['doji'], frames: { daily: { base: 1 } } }
          : url.includes('datasets')
            ? { items: [minute, short, daily, index], next_cursor: null }
            : opts?.method === 'POST'
              ? {
                  id,
                  dataset_id: short.id,
                  status: 'cancelled',
                  created_at: '2022-01-01',
                }
              : [],
    }));
  global.fetch = mock;
  render(<Patterns />);
  const type = await screen.findByLabelText('Asset type');
  fireEvent.change(type, { target: { value: 'stock' } });
  const frame = screen.getByLabelText('Base timeframe');
  fireEvent.change(frame, { target: { value: '1m' } });
  expect(screen.queryByLabelText('Version')).toBeNull();
  fireEvent.change(frame, { target: { value: '1d' } });
  const version = screen.getByLabelText<HTMLSelectElement>('Version');
  expect(version.value).toBe(daily.id);
  fireEvent.change(version, { target: { value: short.id } });
  expect(version.selectedOptions[0]).toHaveTextContent(/^dddddddd · 50 bars/);
  const ranges = screen.getAllByText('2020-11-12 – 2021-01-01');
  expect(ranges).toHaveLength(2);
  ranges.forEach((range) => expect(range).toBeVisible());
  expect(
    screen.getByRole('complementary', { name: 'What will be tested?' }),
  ).toHaveTextContent('1, 5, 10, and 20 daily bars');
  fireEvent.change(screen.getByLabelText('Total cost per trade (%)'), {
    target: { value: '0.08' },
  });
  fireEvent.click(screen.getByText('Analyze patterns'));
  await waitFor(() =>
    expect(
      JSON.parse(
        mock.mock.calls.find(
          ([url, opts]) => url.endsWith('/patterns') && opts?.method === 'POST',
        )?.[1].body,
      ).dataset_id,
    ).toBe(short.id),
  );
});

test('links a separate timeframe, requires validation and excludes duplicate versions', async () => {
  const primary = {
    ...dataset,
    source_format: 'us-equity-series',
    instrument_key: 'us:TEST',
  };
  const other = {
    ...primary,
    id: 'b'.repeat(64),
    source_format: 'pattern-daily',
    candle_count: 12000,
  };
  const mock = jest
    .fn()
    .mockImplementation(async (url: string, opts?: RequestInit) => ({
      ok: true,
      json: async () =>
        url.endsWith('catalog')
          ? {
              events: ['doji'],
              states: ['trend_up'],
              frames: { minute: { base: 1 }, daily: { base: 1, '1w': 5 } },
            }
          : url.includes('datasets')
            ? {
                items: [primary, other, { ...primary, id: 'c'.repeat(64) }],
                next_cursor: null,
              }
            : opts?.method === 'POST'
              ? {
                  id,
                  dataset_id: id,
                  status: 'cancelled',
                  created_at: '2022-01-01',
                }
              : [],
    }));
  global.fetch = mock;
  render(<Patterns />);
  fireEvent.change(await screen.findByLabelText('Base timeframe'), {
    target: { value: '1m' },
  });
  fireEvent.click(screen.getByText('Combine'));
  fireEvent.click(screen.getByRole('button', { name: 'doji' }));
  fireEvent.click(screen.getByText(/Add another asset or timeframe/));
  const check = screen.getByLabelText<HTMLInputElement>(
    'Run robustness checks',
  );
  expect(check.disabled && check.checked).toBe(true);
  expect(screen.queryByText(/Compare other assets/)).toBeNull();
  expect(
    screen.getAllByLabelText<HTMLSelectElement>('Base timeframe')[1].value,
  ).toBe('1d');
  fireEvent.change(screen.getByLabelText('Signal timeframe'), {
    target: { value: '1w' },
  });
  fireEvent.change(screen.getByLabelText('Maximum age (min)'), {
    target: { value: '30' },
  });
  fireEvent.change(screen.getByLabelText('Total cost per trade (%)'), {
    target: { value: '0.08' },
  });
  fireEvent.click(screen.getByText('Analyze patterns'));
  await waitFor(() =>
    expect(
      mock.mock.calls.find(
        ([url, opts]) => url.endsWith('/patterns') && opts?.method === 'POST',
      ),
    ).toBeTruthy(),
  );
  const body = JSON.parse(
    mock.mock.calls.find(
      ([url, opts]) => url.endsWith('/patterns') && opts?.method === 'POST',
    )?.[1].body,
  );
  expect(body.combination).toEqual(['doji']);
  expect(body.dataset_id).toBe(id);
  expect(body.contexts).toEqual([
    { dataset_id: other.id, condition: 'trend_up@1w:1:0', max_age_minutes: 30 },
  ]);
  expect(body.robustness.additional).toEqual([]);
});

test('explains unattainable evidence and refreshes the sample bound', async () => {
  const mock = jest.fn().mockImplementation(async () => ({
    ok: true,
    json: async () => ({
      family_size: 4740,
      minimum_blocks: 18,
      minimum_pairs: 30,
      partition: 'validation',
      checks: [
        {
          instrument: 'BTC/EUR',
          frame: 'base',
          horizon: 5,
          max_blocks: 4,
          max_groups: 1,
          review_additional_bars: 155000,
          max_pairs: 8,
          minimum_bars: 42000,
          additional_bars: 1234,
          feasible: false,
        },
      ],
    }),
  }));
  global.fetch = mock;
  const page = render(<Capacity key="a" body="{}" unit="1h" />);
  fireEvent.click(await screen.findByText('Descriptive only'));
  expect(screen.getByText(/4 .*18 required blocks/)).toBeTruthy();
  expect(screen.getByText('5 × 1h')).toBeTruthy();
  expect(screen.getByText('42,000')).toBeTruthy();
  expect(screen.getByText('155,000')).toBeTruthy();
  expect(screen.getByText('1,234')).toBeTruthy();
  mock.mockResolvedValueOnce({ ok: true, json: async () => ({ checks: [] }) });
  page.rerender(<Capacity key="b" body='{"studies":2}' unit="1h" />);
  expect(screen.queryByText('Descriptive only')).toBeNull();
  await screen.findByText('Sample check unavailable');
});

test('freezes the full attempt limit at the first scan and reuses a saved plan', async () => {
  const plan = { question: 'test trend', budget: 6, external: 1 };
  const mock = jest
    .fn()
    .mockImplementation(async (url: string, opts?: RequestInit) => ({
      ok: true,
      json: async () =>
        url.endsWith('catalog')
          ? { events: ['doji'] }
          : url.endsWith('/plans')
            ? [{ ...plan, local: 2, remaining: 3 }]
            : url.includes('datasets')
              ? { items: [dataset], next_cursor: null }
              : opts?.method === 'POST'
                ? {
                    id,
                    dataset_id: id,
                    status: 'cancelled',
                    created_at: '2022-01-01',
                  }
                : [],
    }));
  global.fetch = mock;
  render(<Patterns />);
  await screen.findByText('test trend');
  const select = screen.getByLabelText('Research plan');
  fireEvent.change(select, { target: { value: 'plan:test trend' } });
  expect(screen.getByText(/3 remaining/)).toBeTruthy();
  expect(screen.queryByLabelText('Previous attempts at this idea')).toBeNull();
  fireEvent.change(select, { target: { value: 'new' } });
  fireEvent.change(screen.getByLabelText('Research question'), {
    target: { value: 'my question' },
  });
  fireEvent.change(screen.getByLabelText('Attempt limit'), {
    target: { value: '5' },
  });
  fireEvent.change(screen.getByLabelText('Attempts outside this plan'), {
    target: { value: '2' },
  });
  expect(screen.getByText('Attempts available in this plan · 3')).toBeVisible();
  fireEvent.change(screen.getByLabelText('Total cost per trade (%)'), {
    target: { value: '0.3' },
  });
  fireEvent.click(screen.getByText('Analyze patterns'));
  await screen.findByText('Review settings');
  const call = mock.mock.calls.find(
    ([url, opts]) => url.endsWith('/patterns') && opts?.method === 'POST',
  );
  expect(JSON.parse(call![1].body)).toMatchObject({
    studies: 5,
    research_plan: { question: 'my question', budget: 5, external: 2 },
  });
});

function evidenceFixture() {
  const effect = {
    pairs: 30,
    blocks: 30,
    wins: 21,
    net: 4,
    excess: 7,
    adjusted: 0.11,
    median_block: 2,
    interval: [1, 3] as [number, number],
    grouped: { width: 5, wins: 4, blocks: 6 },
  };
  const options = {
    horizons: [1],
    all_frames: false,
    auto_pairs: false,
    stop: 100,
    target: 200,
    additional: [],
  };
  const sample: Asset = {
    id,
    instrument: 'TEST',
    first: data.config.first,
    last: data.config.last,
    bars: 9000,
    reports: [
      {
        frame: 'base',
        split: data.config.first,
        gap: 144,
        block: 720,
        searched: [],
        overlap: [],
        rows: [
          {
            pattern: 'doji',
            horizon: 1,
            side: 'long',
            grade: 'unconfirmed',
            cost_scenarios: [
              [0, 12],
              [8, 4],
              [16, -4],
            ],
            controls: ['none'],
            discovery: [effect],
            validation: [effect],
            years: [],
            regimes: [],
            exit_net: 1,
            hits: {},
          },
        ],
      },
    ],
  };
  return { sample, options, effect };
}
test('loads only the selected evidence and retries a mismatched finding', async () => {
  const { sample, options } = evidenceFixture();
  const panel = sample.reports[0];
  const full = panel.rows[0];
  const preview = {
    detail: '0.0.0',
    pattern: full.pattern,
    side: full.side,
    horizon: full.horizon,
    grade: full.grade,
    validation: [{ pairs: 30, net: 4, excess: 7 }],
  };
  panel.rows = [preview, { ...preview, detail: '0.0.1', pattern: 'pin_bar' }];
  expect(assets([sample])).toBe(true);
  preview.detail = '0.1.0';
  expect(assets([sample])).toBe(false);
  preview.detail = '0.0.0';
  const mock = jest
    .fn()
    .mockResolvedValueOnce({
      ok: true,
      json: async () => ({ ...full, pattern: 'wrong' }),
    })
    .mockResolvedValueOnce({ ok: true, json: async () => full })
    .mockResolvedValueOnce({
      ok: true,
      json: async () => ({ ...full, pattern: 'pin_bar' }),
    });
  global.fetch = mock;
  render(
    <RobustResults
      assets={[sample]}
      options={options}
      report={{ ...data, results: [] }}
      id={id}
      reuse={() => {}}
    />,
  );
  fireEvent.click(await screen.findByText('Retry'));
  expect(await screen.findByText('Adjusted sign test')).toBeVisible();
  expect(mock).toHaveBeenCalledTimes(2);
  fireEvent.click(screen.getByRole('button', { name: /pin bar/ }));
  await screen.findByText('Adjusted sign test');
  expect(mock.mock.calls.map(([url]) => url)).toEqual(
    ['0.0.0', '0.0.0', '0.0.1'].map(
      (key) => '/api/research/patterns/' + id + '/report?finding=' + key,
    ),
  );
});

test('separates absolute net returns, contrasts and descriptive grouping', () => {
  const { sample, options, effect } = evidenceFixture();
  expect(assets([sample])).toBe(true);
  render(
    <RobustResults
      assets={[sample]}
      options={options}
      report={{ ...data, results: [] }}
      id={id}
      reuse={() => {}}
    />,
  );
  expect(screen.getByText('Adjusted sign test')).toBeVisible();
  expect(screen.getByText('Non-tied blocks ≥ 14')).toBeVisible();
  expect(
    screen.getAllByRole('img', { name: 'Below requirements' }),
  ).toHaveLength(2);
  expect(screen.getByRole('option', { name: 'unconfirmed · 1' })).toBeTruthy();
  fireEvent.change(screen.getByLabelText('Evidence'), {
    target: { value: 'stable' },
  });
  expect(screen.queryByText('Adjusted sign test')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }));
  expect(screen.getByText('Median 95% interval · unadjusted')).toBeVisible();
  expect(screen.getByText('4/6')).toBeVisible();
  expect(screen.getByText(/Validation net after costs/)).toHaveTextContent(
    '4 bps',
  );
  const row = sample.reports[0].rows[0];
  Object.assign(row, {
    grade: 'stable',
    review_ready: true,
    grouped_adjusted: null,
  });
  expect(assets([sample])).toBe(false);
  row.review_ready = false;
  expect(assets([sample])).toBe(true);
  Object.assign(row, {
    grade: 'unconfirmed',
    review_ready: undefined,
    grouped_adjusted: undefined,
  });
  effect.adjusted = 1.01;
  expect(assets([sample])).toBe(false);
  effect.adjusted = 0.11;
  effect.blocks = 31;
  expect(assets([sample])).toBe(false);
  effect.blocks = 30;
  effect.grouped.wins = 7;
  expect(assets([sample])).toBe(false);
});

test('keeps small effects and p-values above the cutoff distinguishable', async () => {
  const { basisPoints, probability } = await import('./evidence');
  expect(basisPoints(-0.00012, 'es')).toBe('-0,00012');
  expect(probability(0.0500001, 'es')).toBe('> 0,05');
  expect(probability(0.05, 'en')).toBe('0.05');
  expect(probability(null, 'en')).toBe('—');
});

test('retries a saved study read without submitting another analysis', async () => {
  window.history.replaceState(null, '', '?study=' + id);
  let reports = 0;
  const mock = jest.fn(async (url: string, _opts?: RequestInit) => {
    if (url.endsWith('/report') && ++reports === 1) throw Error('offline');
    return {
      ok: true,
      json: async () =>
        url.endsWith('catalog')
          ? { events: ['doji'] }
          : url.includes('datasets')
            ? { items: [dataset], next_cursor: null }
            : url.endsWith('/report')
              ? data
              : url.endsWith(id)
                ? {
                    id,
                    dataset_id: id,
                    status: 'completed',
                    created_at: '2022-01-01',
                  }
                : [],
    };
  });
  global.fetch = mock as unknown as typeof fetch;
  render(<Patterns />);
  fireEvent.click(await screen.findByRole('button', { name: 'Retry' }));
  await screen.findByRole('button', { name: 'doji' });
  expect(reports).toBe(2);
  expect(mock.mock.calls.some(([, opts]) => opts?.method === 'POST')).toBe(
    false,
  );
});

test('appends older studies once and refreshes only new and unfinished jobs', async () => {
  const make = (i: number) => ({
    id: i.toString(16).padStart(8, '0') + 'b'.repeat(56),
    status: i === 49 ? 'running' : 'completed',
    dataset_id: id,
    created_at: '2025-01-01',
  });
  const first = Array.from({ length: 50 }, (_, i) => make(i + 1));
  let attempts = 0;
  const mock = jest.fn().mockImplementation(async (url: string) => {
    const query = new URL(url, 'http://localhost').searchParams;
    if (query.has('before') && ++attempts === 1) throw Error('offline');
    return {
      ok: true,
      json: async () =>
        url.includes('datasets')
          ? { items: [dataset], next_cursor: null }
          : url.endsWith('catalog')
            ? { events: ['doji'] }
            : url.endsWith('/patterns')
              ? first
              : query.has('after') && query.get('after') === first[0].id
                ? [make(0)]
                : query.has('watch')
                  ? [{ ...make(49), status: 'completed' }]
                  : query.has('before')
                    ? [make(51)]
                    : [],
    };
  });
  global.fetch = mock;
  render(<Patterns />);
  fireEvent.click(await screen.findByRole('button', { name: /Study history/ }));
  fireEvent.click(await screen.findByText('Load more'));
  await screen.findByText(/Study history could not be updated/);
  expect(screen.getByText('50 / 50 loaded')).toBeVisible();
  fireEvent.click(screen.getByText('Retry'));
  await screen.findByText('52 / 52 loaded');
  await waitFor(() =>
    expect(screen.getByRole('button', { name: 'Study history' })).toBeVisible(),
  );
  expect(screen.queryByText('Load more')).toBeNull();
  const urls = mock.mock.calls.map(([url]) => url);
  expect(urls.filter((url) => url.endsWith('/patterns'))).toHaveLength(1);
  expect(
    urls.filter((url) => url.endsWith('?before=' + make(50).id)),
  ).toHaveLength(2);
  expect(urls.some((url) => url.endsWith('?watch=' + make(49).id))).toBe(true);
  fireEvent.change(screen.getByLabelText('Search studies'), {
    target: { value: make(51).id },
  });
  expect(screen.getByText('1 / 52 loaded')).toBeVisible();
  fireEvent.change(screen.getByLabelText('Search studies'), {
    target: { value: 'no matching record' },
  });
  expect(screen.getByText('No matching studies.')).toBeVisible();
});

test('keeps positive equity screens exploratory without a calendar digest', async () => {
  const { Results } = await import('./results');
  const results = [{ ...row, status: 'positive' }];
  const config = { ...data.config, source: 'pattern-daily' };
  const view = render(
    <Results
      datasetId={id}
      data={{ ...data, config, results }}
      id={id}
      reuse={() => {}}
    />,
  );
  expect(
    screen.getByText('Unverified calendar. Exploratory results only.'),
  ).toBeVisible();
  expect(screen.getByText('Candidates · 0')).toBeVisible();
  view.rerender(
    <Results
      datasetId={id}
      data={{ ...data, config: { ...config, calendar_sha256: id }, results }}
      id={id}
      reuse={() => {}}
    />,
  );
  expect(screen.getByText('Candidates · 1')).toBeVisible();
  expect(screen.getByText(/Patterns only. Use a matching/)).toBeVisible();
});

test('distinguishes study phases, failed calculations and legacy history', () => {
  const base = {
    id,
    dataset_id: id,
    status: 'running',
    created_at: '2021-01-01',
  };
  const t = (key: string) => key;
  expect(studyStatus(job(base), t)).toBe('running');
  const progress = { phase: 'scanning', completed: 1, total: 3 };
  expect(studyStatus(job({ ...base, progress }), t)).toBe(
    'Testing patterns · Histories processed 1/3',
  );
  expect(
    studyStatus(
      job({
        ...base,
        progress,
        status: 'failed',
        error_code: 'loading_failed',
      }),
      t,
    ),
  ).toBe('Could not read prices');
  expect(() =>
    job({ ...base, progress: { ...progress, completed: 4 } }),
  ).toThrow();
  expect(() => job({ ...base, error_code: 'private message' })).toThrow();
});

test('locks the exact scan with prior attempts included and displays the family ID', async () => {
  const send = jest.fn();
  global.fetch = jest.fn(async (url: string, opts?: RequestInit) => ({
    ok: true,
    json: async () => {
      if (url.endsWith('catalog')) return { events: ['doji'] };
      if (url.includes('datasets'))
        return { items: [dataset], next_cursor: null };
      if (url.endsWith('/preregister')) {
        const batch = JSON.parse(String(opts?.body));
        send(batch);
        const [item] = batch;
        return [
          {
            id,
            dataset_id: id,
            status: 'cancelled',
            created_at: '2022-01-01',
            configuration: JSON.stringify({
              ...item,
              research_plan: {
                ...item.research_plan,
                preregistration: 'b'.repeat(64),
              },
            }),
          },
        ];
      }
      return [];
    },
  })) as unknown as typeof fetch;
  render(<Patterns />);
  fireEvent.change(await screen.findByLabelText('Research plan'), {
    target: { value: 'freeze' },
  });
  fireEvent.change(screen.getByLabelText('Research question'), {
    target: { value: 'Fixed conditions' },
  });
  fireEvent.change(screen.getByLabelText('Attempts outside this plan'), {
    target: { value: '4' },
  });
  fireEvent.change(screen.getByLabelText('Total cost per trade (%)'), {
    target: { value: '0.3' },
  });
  fireEvent.click(screen.getByText('Lock and analyze'));
  await screen.findByText(/Locked design · bbbbbbbb/);
  expect(send).toHaveBeenCalledWith([
    expect.objectContaining({
      studies: 5,
      research_plan: { question: 'Fixed conditions', budget: 5, external: 4 },
    }),
  ]);
});

test('names the context that limits an otherwise long study', async () => {
  global.fetch = jest.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      family_size: 328,
      minimum_blocks: 14,
      minimum_pairs: 30,
      partition: 'validation',
      contexts: [
        { instrument: 'ETH/EUR', timeframe: '1h', additional_bars: 207 },
      ],
      checks: [
        {
          instrument: 'BTC/EUR',
          frame: 'base',
          horizon: 1,
          max_blocks: 180,
          max_groups: 36,
          max_pairs: 210,
          minimum_bars: 50000,
          additional_bars: 0,
          feasible: false,
          review_feasible: false,
        },
      ],
    }),
  });
  render(<Capacity body="{}" unit="1h" />);
  fireEvent.click(await screen.findByText('Descriptive only'));
  expect(screen.getByText(/Insufficient context history/)).toBeVisible();
  expect(screen.getByText(/ETH\/EUR · 1h · Bars needed 207/)).toBeVisible();
});
