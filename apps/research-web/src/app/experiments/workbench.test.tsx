import { fireEvent, render, screen } from '@testing-library/react';

import { ExperimentWorkbench } from './workbench';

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

beforeEach(() => {
  global.fetch = mockFetch;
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
  await screen.findByRole('option', { name: /BTC\/EUR/ });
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
  await screen.findByRole('option', { name: /BTC\/EUR/ });
  fireEvent.click(
    screen.getByRole('button', { name: 'Load moving average example' }),
  );
  const editor = screen.getByRole('textbox', {
    name: 'Experiment configuration (JSON)',
  });
  expect((editor as HTMLTextAreaElement).value).toContain('"period_grid"');
  fireEvent.click(
    screen.getByRole('button', { name: 'Apply 80 bps taker commission' }),
  );
  expect(JSON.parse((editor as HTMLTextAreaElement).value)).toMatchObject({
    period_grid: [
      { fast_period: 2, slow_period: 4 },
      { fast_period: 3, slow_period: 6 },
    ],
    parameters: { costs: { commission_bps: '80', spread_bps: '10' } },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Run experiment' }));
  expect(await screen.findByText('Proposed periods')).toBeVisible();
  expect(screen.getByText('2 / 4')).toBeVisible();
});
