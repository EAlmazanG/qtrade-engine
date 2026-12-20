import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import Patterns from './page';
import { report } from './contract';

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
  fireEvent.change(await screen.findByLabelText('Round trip (bps)'), {
    target: { value: '8' },
  });
  fireEvent.click(screen.getByText('Analyze patterns'));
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
  expect(screen.queryByRole('button', { name: /doji · 1 ·/ })).toBeNull();
  expect(screen.getByRole('button', { name: /doji · 5 ·/ })).toBeTruthy();
  fireEvent.click(screen.getByText(/Refine combination/));
  expect(reuse).toHaveBeenCalledWith(['doji', 'high_volume']);
});
