import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import Patterns from './page';
import { report, toBasisPoints, costPercent } from './contract';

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
  fireEvent.change(await screen.findByLabelText('Total cost per trade (%)'), {
    target: { value: '0,08' },
  });
  fireEvent.click(screen.getByText('Combine'));
  fireEvent.click(screen.getByRole('button', { name: 'doji' }));
  expect(
    (screen.getByText('Analyze patterns') as HTMLButtonElement).disabled,
  ).toBe(true);
  fireEvent.click(screen.getByText('Scan all patterns'));
  fireEvent.click(screen.getByRole('button', { name: /Study history/ }));
  expect(screen.queryByRole('button', { name: 'Analyze patterns' })).toBeNull();
  fireEvent.click(screen.getByText('New study'));
  expect(
    (screen.getByLabelText('Total cost per trade (%)') as HTMLInputElement)
      .value,
  ).toBe('0,08');
  fireEvent.click(screen.getByText('Analyze patterns'));
  const post = fetchMock.mock.calls.find(([, opts]) => opts?.method === 'POST');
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
  const post = fetchMock.mock.calls.find(([, opts]) => opts?.method === 'POST');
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
          ? { events: ['doji'], frames: { hourly: { base: 1, '4h': 4 } } }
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
  fireEvent.change(await screen.findByLabelText('History'), {
    target: { value: id },
  });
  fireEvent.click(await screen.findByLabelText('Run robustness checks'));
  const horizons = screen.getByLabelText(/Horizons in original/);
  fireEvent.change(horizons, { target: { value: '5, 5' } });
  expect(screen.getByRole('alert').textContent).toMatch(/distinct horizons/);
  fireEvent.change(horizons, { target: { value: '50, 5' } });
  fireEvent.change(screen.getByLabelText('Total cost per trade (%)'), {
    target: { value: '0,1' },
  });
  fireEvent.click(screen.getByLabelText(/Explore up to/));
  fireEvent.click(screen.getByLabelText(/SECOND/));
  fireEvent.click(screen.getByText('Analyze patterns'));
  const post = mock.mock.calls.find(([, opts]) => opts?.method === 'POST');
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
