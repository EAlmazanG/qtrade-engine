import { fireEvent, render, screen } from '@testing-library/react';

import { ResearchWorkbench } from './research-workbench';

const id = 'a'.repeat(64);
const mockFetch = jest.fn();

beforeEach(() => {
  global.fetch = mockFetch;
  window.history.replaceState(null, '', '/');
  mockFetch.mockReset().mockImplementation(async (url: string) => {
    const resources: Record<string, unknown> = {
      '/api/research/datasets': {
        items: [
          {
            id,
            instrument: 'BTC/EUR',
            candle_count: 3,
            first_opened_at: '2026-01-01T09:00:00Z',
            last_closed_at: '2026-01-01T12:00:00Z',
          },
        ],
        next_cursor: null,
      },
      '/api/research/strategies': {
        items: [
          {
            id: 'close-threshold',
            name: 'Close threshold',
            version: 1,
            fields: [
              {
                path: 'threshold',
                label: 'Close threshold',
                unit: 'EUR',
                default: '100',
              },
            ],
          },
        ],
      },
      '/api/research/runs': { id, status: 'queued', error_code: null },
      [`/api/research/runs/${id}`]: {
        id,
        status: 'completed',
        error_code: null,
      },
      [`/api/research/runs/${id}/report`]: {
        run_id: id,
        manifest: { instrument: 'BTC/EUR' },
        result: {
          gross_pnl: '-10',
          net_pnl: '-16.0603',
          total_cost: '6.0603',
          net_return: '-0.0160603',
          max_drawdown: '0.0160603',
          equity_curve: [],
          fills: [],
        },
      },
    };
    return { ok: true, json: async () => resources[url] };
  });
  jest.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
});

afterEach(() => jest.restoreAllMocks());

test('uses the strategy schema and opens a durable backtest report', async () => {
  render(<ResearchWorkbench />);
  const threshold = await screen.findByRole('textbox', {
    name: /close threshold/i,
  });
  expect(threshold).toHaveValue('100');
  fireEvent.change(threshold, { target: { value: '101' } });
  fireEvent.click(screen.getByRole('button', { name: 'Run backtest' }));

  expect(
    await screen.findByRole('heading', { name: 'Run report' }),
  ).toBeVisible();
  expect(screen.getByText('-16.0603 EUR')).toBeVisible();
  expect(window.location.search).toBe('?run=' + id);
  expect(mockFetch).toHaveBeenCalledWith(
    '/api/research/runs',
    expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({
        dataset_id: id,
        strategy: 'close-threshold',
        parameters: { threshold: '101', costs: {} },
      }),
    }),
  );
});

test('recovers a report by run ID and exposes its original JSON', async () => {
  render(<ResearchWorkbench initialRunId={id} />);
  expect(
    await screen.findByRole('link', { name: 'Download JSON' }),
  ).toHaveAttribute('href', `/api/research/runs/${id}/report`);
  expect(
    mockFetch.mock.calls.some(([url]) => url === '/api/research/runs'),
  ).toBe(false);
});

test('shows the worker error for a failed run', async () => {
  mockFetch
    .mockImplementationOnce(async () => ({
      ok: true,
      json: async () => ({ items: [], next_cursor: null }),
    }))
    .mockImplementationOnce(async () => ({
      ok: true,
      json: async () => ({ items: [] }),
    }))
    .mockImplementationOnce(async () => ({
      ok: true,
      json: async () => ({
        id,
        status: 'failed',
        error_code: 'invalid_run_data',
      }),
    }));
  render(<ResearchWorkbench initialRunId={id} />);
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'invalid_run_data',
  );
});

test('associates a server validation error with its parameter field', async () => {
  const normal = mockFetch.getMockImplementation();
  mockFetch.mockImplementation(async (url: string) => {
    if (url === '/api/research/runs') {
      return {
        ok: false,
        status: 422,
        json: async () => ({
          detail: { message: 'Enter a positive decimal', field: 'threshold' },
        }),
      };
    }
    return normal?.(url);
  });

  render(<ResearchWorkbench />);
  const threshold = await screen.findByRole('textbox', {
    name: /close threshold/i,
  });
  fireEvent.change(threshold, { target: { value: '0' } });
  fireEvent.click(screen.getByRole('button', { name: 'Run backtest' }));
  expect(await screen.findByText('Enter a positive decimal')).toHaveAttribute(
    'role',
    'alert',
  );
  expect(threshold).toHaveAccessibleDescription('Enter a positive decimal');
});
