import { fireEvent, render, screen, within } from '@testing-library/react';

import { HistoryTable } from './history-table';
import { LocaleProvider } from './locale';
import { ResearchWorkbench } from './research-workbench';

const id = 'a'.repeat(64);
const mockFetch = jest.fn();

beforeEach(() => {
  global.fetch = mockFetch;
  window.history.replaceState(null, '', '/');
  mockFetch.mockReset().mockImplementation(async (url: string) => {
    const resources: Record<string, unknown> = {
      '/api/local/connections': { alpaca: true, massive: false },
      '/api/research/datasets': {
        items: [
          {
            id,
            instrument: 'BTC/EUR',
            source_format: 'kraken-ohlcvt',
            candle_count: 3,
            first_opened_at: '2026-01-01T09:00:00Z',
            last_closed_at: '2026-01-01T12:00:00Z',
          },
        ],
        next_cursor: null,
      },
      '/api/research/fee-profiles?market=spot-EUR': [
        {
          id: 'd'.repeat(64),
          market: 'spot-EUR',
          name: 'Kraken Pro · Taker · $0+ · 0.8%',
          source: 'https://example.com',
          costs: { commission_bps: '80', minimum_fee: '0' },
        },
      ],
      '/api/research/strategies': {
        items: [
          {
            id: 'close-threshold',
            name: 'Close threshold',
            version: 1,
            share_cost_fields: [
              {
                path: 'costs.commission_per_share',
                label: 'Commission per share',
                unit: 'USD',
                default: '0',
              },
              {
                path: 'costs.maximum_fee_bps',
                label: 'Maximum commission',
                unit: 'bps',
                default: '100',
              },
            ],
            assessment_cost_fields: [
              {
                path: 'costs.sell_assessment_bps',
                label: 'Sell assessment on notional',
                unit: 'bps',
                default: '0',
              },
              {
                path: 'costs.sell_assessment_per_share',
                label: 'Sell assessment per share',
                unit: 'USD',
                default: '0',
              },
              {
                path: 'costs.maximum_sell_share_assessment',
                label: 'Per-share assessment cap',
                unit: 'USD',
                default: '0',
              },
            ],
            fields: [
              {
                path: 'threshold',
                label: 'Close threshold',
                unit: 'EUR',
                default: '100',
              },
              {
                path: 'costs.commission_bps',
                label: 'Commission',
                unit: 'bps',
                default: '50',
              },
              {
                path: 'costs.spread_bps',
                label: 'Spread',
                unit: 'bps',
                default: '10',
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
    return {
      ok: true,
      json: async () =>
        resources[url.replace('?limit=100&include_patterns=true', '')],
    };
  });
  jest.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
});

afterEach(() => jest.restoreAllMocks());

test('uses the strategy schema and opens a durable backtest report', async () => {
  render(<ResearchWorkbench />);
  fireEvent.click(screen.getByRole('button', { name: /New backtest/ }));
  const threshold = await screen.findByRole('textbox', {
    name: /close threshold/i,
  });
  expect(threshold).toHaveValue('100');
  expect(
    screen.getByRole('region', { name: /Entry and exit rules/ }),
  ).toContainElement(threshold);
  const costs = within(screen.getByRole('region', { name: /Execution costs/ }));
  expect(costs.getByLabelText('Fee profile')).toBeVisible();
  expect(costs.getByRole('textbox', { name: /commission/i })).toBeVisible();
  expect(costs.getByRole('textbox', { name: /spread/i })).toBeVisible();
  expect(
    screen.getByRole('heading', { name: 'Backtest summary' }),
  ).toBeVisible();
  fireEvent.change(threshold, { target: { value: '101' } });
  fireEvent.change(screen.getByRole('textbox', { name: /spread/i }), {
    target: { value: '7' },
  });
  expect(screen.getByRole('textbox', { name: /commission/i })).toHaveValue(
    '50',
  );
  await screen.findByText('Kraken Pro · Taker · $0+ · 0.8%');
  fireEvent.change(screen.getByLabelText('Fee profile'), {
    target: { value: 'public:Kraken Pro · Taker · $0+ · 0.8%' },
  });
  expect(screen.getByRole('textbox', { name: /commission/i })).toHaveValue(
    '80',
  );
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
        parameters: {
          threshold: '101',
          costs: { commission_bps: '80', spread_bps: '7' },
        },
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
  mockFetch.mockImplementationOnce(async () => ({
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
  mockFetch.mockResolvedValueOnce({
    ok: true,
    json: async () => ({ id, status: 'queued', error_code: null }),
  });
  fireEvent.click(screen.getByText('Retry backtest'));
  expect(await screen.findByText('Run report')).toBeVisible();
  expect(mockFetch).toHaveBeenCalledWith(
    '/api/research/runs/' + id + '/retry',
    { method: 'POST' },
  );
});

test('cancels a running backtest and can retry the same job', async () => {
  let status = 'running';
  mockFetch.mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => {
      if (url.endsWith('/cancel')) status = 'cancelled';
      if (url.endsWith('/retry')) status = 'queued';
      return { id, status, error_code: null };
    },
  }));
  render(<ResearchWorkbench initialRunId={id} />);
  fireEvent.click(await screen.findByText('Cancel backtest'));
  expect(await screen.findByText('Backtest cancelled')).toBeVisible();
  fireEvent.click(screen.getByText('Retry backtest'));
  expect(await screen.findByText('Backtest queued…')).toBeVisible();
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
  fireEvent.click(screen.getByRole('button', { name: /New backtest/ }));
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

test.each([
  ['us-equity-session', 'AAPL'],
  ['us-equity-daily', 'SPY'],
])(
  'registers a %s ZIP and displays its report in USD',
  async (format, symbol) => {
    const equity = {
      id: 'b'.repeat(64),
      instrument: symbol,
      source_format: format,
      candle_count: 210,
      first_opened_at: '2026-11-27T14:30:00Z',
      last_closed_at: '2026-11-27T18:00:00Z',
    };
    const existing = mockFetch.getMockImplementation();
    mockFetch.mockImplementation(async (url: string, init?: RequestInit) => {
      if (init?.method === 'POST' && url.includes(`source_format=${format}`)) {
        return { ok: true, json: async () => equity };
      }
      const original = await existing?.(url, init);
      if (url.endsWith('/report')) {
        const result = await original.json();
        return {
          ok: true,
          json: async () => ({
            ...result,
            manifest: { instrument: symbol, currency: 'USD' },
            result: {
              ...result.result,
              fills: [
                {
                  filled_at: '2026-11-27T14:32:00Z',
                  signal: {
                    side: 'sell',
                    available_at: '2026-11-27T14:32:00Z',
                  },
                  price: '100',
                  reference_price: '100',
                  quantity: '2',
                  commission: '0.35',
                  sell_assessments: '0.00451',
                  cash_after: '1000',
                },
              ],
            },
          }),
        };
      }
      return original;
    });

    render(<ResearchWorkbench />);
    fireEvent.click(screen.getByRole('button', { name: /New backtest/ }));
    await screen.findByRole('textbox', { name: /close threshold/i });
    fireEvent.click(screen.getByRole('button', { name: 'Import file' }));
    fireEvent.change(screen.getByLabelText('File format'), {
      target: { value: format },
    });
    fireEvent.change(screen.getByLabelText('Symbol'), {
      target: { value: symbol.toLowerCase() },
    });
    const upload = screen.getByLabelText('Historical file');
    fireEvent.change(upload, {
      target: { files: [new File(['fixture'], 'session.zip')] },
    });
    const form = upload.closest('form');
    if (!form) throw new Error('Missing dataset form');
    fireEvent.submit(form);
    expect(
      await screen.findByRole('textbox', { name: 'Close threshold USD' }),
    ).toBeVisible();
    expect(mockFetch).toHaveBeenCalledWith(
      `/api/research/datasets?instrument=${symbol}&source_format=${format}`,
      expect.objectContaining({ method: 'POST' }),
    );
    fireEvent.change(screen.getByLabelText('Commission model'), {
      target: { value: 'assessed' },
    });
    fireEvent.change(
      screen.getByRole('textbox', { name: 'Commission per share USD' }),
      {
        target: { value: '0.0035' },
      },
    );
    fireEvent.click(screen.getByRole('button', { name: 'Run backtest' }));
    expect(await screen.findByText('-16.0603 USD')).toBeVisible();
    expect(
      screen.getByRole('columnheader', { name: 'Sell assessments (USD)' }),
    ).toBeVisible();
    expect(screen.getByRole('cell', { name: '0.00451' })).toBeVisible();
    const submitted = mockFetch.mock.calls.find(
      ([path, options]) =>
        path === '/api/research/runs' && options?.method === 'POST',
    );
    expect(JSON.parse(submitted?.[1].body).parameters.costs).toMatchObject({
      commission_bps: '0',
      commission_per_share: '0.0035',
      maximum_fee_bps: '100',
      sell_assessment_bps: '0',
      sell_assessment_per_share: '0',
      maximum_sell_share_assessment: '0',
    });
  },
);

test('switches strategy fields and submits the selected strategy', async () => {
  const initial = mockFetch.getMockImplementation();
  mockFetch.mockImplementation(async (url: string, init?: RequestInit) => {
    const response = await initial?.(url, init);
    if (!url.endsWith('/strategies')) return response;
    const catalog = await response.json();
    return {
      ok: true,
      json: async () => ({
        items: [
          ...catalog.items,
          {
            id: 'moving-average',
            name: 'Moving average crossover',
            version: 1,
            fields: [
              {
                path: 'fast_period',
                label: 'Fast period',
                unit: 'bars',
                default: '10',
              },
              {
                path: 'slow_period',
                label: 'Slow period',
                unit: 'bars',
                default: '30',
              },
            ],
          },
        ],
      }),
    };
  });

  render(<ResearchWorkbench />);
  fireEvent.click(screen.getByRole('button', { name: /New backtest/ }));
  const strategy = await screen.findByRole('combobox', { name: 'Strategy' });
  fireEvent.change(strategy, { target: { value: 'moving-average' } });
  const fast = screen.getByRole('textbox', { name: 'Fast period bars' });
  expect(fast).toHaveValue('10');
  expect(
    screen.queryByRole('textbox', { name: /close threshold/i }),
  ).toBeNull();
  fireEvent.change(fast, { target: { value: '6' } });
  fireEvent.click(screen.getByRole('button', { name: 'Run backtest' }));
  expect(
    await screen.findByRole('heading', { name: 'Run report' }),
  ).toBeVisible();
  expect(mockFetch).toHaveBeenCalledWith(
    '/api/research/runs',
    expect.objectContaining({
      body: JSON.stringify({
        dataset_id: id,
        strategy: 'moving-average',
        parameters: { fast_period: '6', slow_period: '30', costs: {} },
      }),
    }),
  );
});

test('searches stored history by symbol and prepares a version import', async () => {
  const existing = mockFetch.getMockImplementation();
  mockFetch.mockImplementation(async (url: string, init?: RequestInit) => {
    if (url === '/api/research/datasets?limit=100&include_patterns=true') {
      const first = await (await existing?.(url, init)).json();
      return {
        ok: true,
        json: async () => ({ ...first, next_cursor: 'a'.repeat(64) }),
      };
    }
    if (
      url ===
      '/api/research/datasets?limit=100&include_patterns=true&after=' +
        'a'.repeat(64)
    ) {
      return {
        ok: true,
        json: async () => ({
          items: [
            {
              id: 'b'.repeat(64),
              instrument: 'QQQ',
              source_format: 'us-equity-daily',
              candle_count: 7,
              first_opened_at: '2021-03-23T13:30:00Z',
              last_closed_at: '2021-03-31T20:00:00Z',
            },
          ],
          next_cursor: null,
        }),
      };
    }
    return existing?.(url, init);
  });
  render(<ResearchWorkbench assetsOnly />);
  await screen.findByLabelText('Stored symbol');
  fireEvent.change(screen.getByLabelText('Find a symbol'), {
    target: { value: 'invesco' },
  });
  expect(screen.getAllByText('Invesco QQQ Trust')).toHaveLength(2);
  fireEvent.click(screen.getByText('History details'));
  expect(screen.getByText('b'.repeat(64))).toBeVisible();
  expect(screen.getByText('us-equity-daily')).toBeVisible();
  expect(screen.getByText(/Coverage · .*UTC/)).toBeVisible();
  fireEvent.change(screen.getByLabelText('Find a symbol'), {
    target: { value: 'qqq' },
  });

  expect(screen.getByLabelText('Base timeframe')).toHaveValue('1d');
  fireEvent.change(screen.getByLabelText('Timeframe'), {
    target: { value: '1h' },
  });
  expect(screen.getByText('No histories match these filters.')).toBeVisible();
  expect(screen.queryByText('Import another version')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }));
  expect(screen.getByLabelText('Find a symbol')).toHaveValue('');
  expect(screen.getByLabelText('Stored symbol')).toHaveValue('QQQ');
  fireEvent.click(
    screen.getByRole('button', { name: 'Import another version' }),
  );
  expect(screen.getByLabelText('Symbol')).toHaveValue('QQQ');
  expect(screen.queryByText('Market data library')).toBeNull();
  expect(screen.getByLabelText('File format')).toHaveValue('us-equity-daily');
  expect(screen.getByLabelText('Historical file')).toBeVisible();
});

test('downloads and selects provider history without a manual upload', async () => {
  const existing = mockFetch.getMockImplementation();
  const bundle = new Blob(['fixture bars']);
  const downloaded = {
    id: 'b'.repeat(64),
    instrument: 'SPY',
    source_format: 'us-equity-series',
    candle_count: 390,
    first_opened_at: '2021-03-31T13:30:00Z',
    last_closed_at: '2021-03-31T20:00:00Z',
  };
  mockFetch.mockImplementation(async (url: string, init?: RequestInit) => {
    if (url === '/api/local/research-history') {
      expect(JSON.parse(String(init?.body))).toEqual({
        source: 'alpaca-iex',
        symbol: 'SPY',
        start: '2021-03-31',
        end: '2021-03-31',
        confirmed_no_actions: false,
      });
      return { ok: true, blob: async () => bundle };
    }
    if (
      url ===
      '/api/research/datasets?instrument=SPY&source_format=us-equity-series'
    ) {
      expect(init?.body).toBe(bundle);
      return { ok: true, json: async () => downloaded };
    }
    return existing?.(url, init);
  });
  render(<ResearchWorkbench assetsOnly />);
  await screen.findByLabelText('Stored symbol');
  fireEvent.click(screen.getByRole('button', { name: 'Download or sync' }));
  fireEvent.change(screen.getByLabelText('Market symbol'), {
    target: { value: 'spy' },
  });
  fireEvent.change(screen.getByLabelText('Start date'), {
    target: { value: '2021-03-31' },
  });
  fireEvent.change(screen.getByLabelText('End date'), {
    target: { value: '2021-03-30' },
  });
  expect(
    screen.getByRole('button', { name: 'Download and save' }),
  ).toBeDisabled();
  expect(screen.getByLabelText('End date')).toHaveAccessibleDescription(
    'End date must be on or after start date.',
  );
  for (const label of ['Start date', 'End date']) {
    fireEvent.change(screen.getByLabelText(label), {
      target: { value: '2021-03-31' },
    });
  }
  fireEvent.click(screen.getByRole('button', { name: 'Download and save' }));
  expect(await screen.findByLabelText('Base timeframe')).toHaveValue('1m');
  expect(screen.getByLabelText('Stored symbol')).toHaveValue('SPY');
});

test('keeps the fixed backtest form separate from completed reports', async () => {
  render(<ResearchWorkbench />);
  expect(screen.getByText('Saved backtests')).toBeVisible();
  expect(mockFetch.mock.calls.map(([url]) => url)).toEqual([
    '/api/research/runs/summaries?limit=8',
  ]);
  expect(screen.queryByText('Run backtest')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: /New backtest/ }));
  expect(await screen.findByText('Run backtest')).toBeVisible();
  expect(screen.queryByText('Saved backtests')).toBeNull();
  expect(window.location.search).toBe('?view=new');
  fireEvent.click(screen.getByRole('button', { name: 'Run history' }));
  expect(screen.getByText('Saved backtests')).toBeVisible();
  expect(window.location.search).toBe('');
  await screen.findByText('Saved runs unavailable.');
});

test('opens a saved Kraken pair for manual sync and returns to the library without submitting', async () => {
  render(<ResearchWorkbench assetsOnly />);
  fireEvent.click(await screen.findByRole('button', { name: /Sync BTC/ }));
  expect(screen.getByLabelText('Market source')).toHaveValue('kraken');
  expect(screen.getByLabelText('Market pair')).toHaveValue('BTC/EUR');
  expect(screen.queryByLabelText('Find a symbol')).toBeNull();
  fireEvent.click(screen.getByText('My assets'));
  expect(screen.getByText('Market data library')).toBeVisible();
  expect(screen.queryByLabelText('Market source')).toBeNull();
  expect(
    mockFetch.mock.calls.some(([url]) => url === '/api/local/research-history'),
  ).toBe(false);
});

test('trims a version and requires confirmation before moving it to removed histories', async () => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  const original = mockFetch.getMockImplementation();
  const row = {
    id: 'b'.repeat(64),
    instrument: 'BTC/EUR',
    source_format: 'kraken-ohlcvt',
    candle_count: 2,
    first_opened_at: '2026-01-01T09:00:00Z',
    last_closed_at: '2026-01-01T11:00:00Z',
  };
  mockFetch.mockImplementation(async (url: string, init?: RequestInit) => {
    if (url.endsWith('/resize') || url.endsWith('/visibility'))
      return { ok: true, json: async () => row };
    if (url.endsWith('archived=true'))
      return {
        ok: true,
        json: async () => ({ items: [row], next_cursor: null }),
      };
    return original?.(url, init);
  });
  render(<ResearchWorkbench assetsOnly />);
  fireEvent.click(
    await screen.findByRole('button', { name: /Edit history BTC/ }),
  );
  fireEvent.change(screen.getByLabelText('End · UTC (exclusive)'), {
    target: { value: '2026-01-01T11:00' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Save version' }));
  const edit = { name: /Edit history BTC.*bbbbbbbb/ };
  fireEvent.click(await screen.findByRole('button', edit));
  expect(mockFetch).toHaveBeenCalledWith(
    '/api/research/datasets/' + id + '/resize',
    expect.objectContaining({
      body: JSON.stringify({
        source_id: id,
        start: '2026-01-01T09:00:00Z',
        stop: '2026-01-01T11:00:00Z',
      }),
    }),
  );
  fireEvent.click(screen.getByRole('button', { name: 'Remove' }));
  expect(
    mockFetch.mock.calls.some(([url]) => url.endsWith('/visibility')),
  ).toBe(false);
  fireEvent.click(screen.getByText('Confirm removal'));
  await screen.findByText('History removed.');
  expect(screen.queryByRole('button', edit)).toBeNull();
  fireEvent.click(screen.getByText('Removed histories'));
  fireEvent.click(await screen.findByText('Restore'));
  expect(await screen.findByRole('button', edit)).toBeVisible();
});

it('resolves a company name to its exact share class before download', async () => {
  render(<ResearchWorkbench assetsOnly />);
  await screen.findByLabelText('Stored symbol');
  fireEvent.click(screen.getByRole('button', { name: 'Download or sync' }));
  const search = screen.getByLabelText('Market symbol');
  fireEvent.change(search, { target: { value: 'alphabet' } });
  expect(
    screen.getByRole('option', { name: /GOOG Alphabet Inc. Class C/ }),
  ).toBeVisible();
  fireEvent.keyDown(search, { key: 'ArrowDown' });
  fireEvent.keyDown(search, { key: 'Enter' });
  expect(search).toHaveValue('GOOGL');
  expect(await screen.findByText('Alphabet Inc. Class A')).toBeVisible();
});

test('explains empty and invalid uploads in Spanish without leaving the import form', async () => {
  localStorage.setItem('qtrade-language', 'es');
  try {
    render(
      <LocaleProvider>
        <ResearchWorkbench assetsOnly />
      </LocaleProvider>,
    );
    expect(await screen.findByText('1 versión')).toBeVisible();
    fireEvent.click(screen.getByText('Importar archivo'));
    const input = screen.getByLabelText('Archivo histórico');
    const form = input.closest('form');
    if (!form) throw new Error('Missing dataset form');
    const submit = (content: string) => {
      fireEvent.change(input, {
        target: { files: [new File([content], 'history.csv')] },
      });
      fireEvent.submit(form);
    };
    mockFetch.mockResolvedValueOnce({
      ok: false,
      json: async () => ({
        detail: { message: 'The file is not valid hourly market data' },
      }),
    });
    submit('');
    expect(screen.getByRole('alert')).toHaveTextContent('no esté vacío');
    submit('invalid');
    expect(await screen.findByText(/velas sean de una hora/)).toBeVisible();
    expect(input).toBeEnabled();
  } finally {
    localStorage.removeItem('qtrade-language');
  }
});

test('explains provider requirements and clears them for public history', async () => {
  const existing = mockFetch.getMockImplementation();
  mockFetch.mockImplementation(async (url: string, init?: RequestInit) =>
    url === '/api/local/connections'
      ? { ok: true, json: async () => ({ alpaca: true, massive: false }) }
      : existing?.(url, init),
  );
  render(<ResearchWorkbench assetsOnly />);
  await screen.findByLabelText('Stored symbol');
  fireEvent.click(screen.getByRole('button', { name: 'Download or sync' }));
  const source = screen.getByLabelText('Market source');
  fireEvent.change(source, { target: { value: 'massive-sip' } });
  expect(
    await screen.findByText(/Connect Massive in Connections/),
  ).toBeVisible();
  expect(
    screen.getByRole('button', { name: 'Download and save' }),
  ).toBeDisabled();
  fireEvent.change(source, { target: { value: 'kraken' } });
  expect(screen.queryByText(/Connect Massive in Connections/)).toBeNull();
  expect(
    screen.getByRole('button', { name: 'Download and save' }),
  ).toBeEnabled();
});

test('rejects a mismatched report and retries the read without resubmitting', async () => {
  const existing = mockFetch.getMockImplementation();
  let wrong = true;
  mockFetch.mockImplementation(async (url: string, init?: RequestInit) => {
    const response = await existing?.(url, init);
    if (wrong && url.endsWith('/report')) {
      wrong = false;
      return {
        ok: true,
        json: async () => ({
          ...(await response.json()),
          run_id: 'e'.repeat(64),
        }),
      };
    }
    return response;
  });
  render(<ResearchWorkbench initialRunId={id} />);
  expect(await screen.findByRole('alert')).toHaveTextContent('did not match');
  expect(screen.queryByText('Run report')).toBeNull();
  fireEvent.click(screen.getByText('Retry'));
  expect(await screen.findByText('Run report')).toBeVisible();
  expect(mockFetch.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(
    false,
  );
});

test('opens patterns from the symbol and keeps replay actions separate', () => {
  const apple = {
    instrument: 'AAPL',
    candle_count: 1170,
    first_opened_at: '2014-06-05T13:30:00Z',
    last_closed_at: '2014-06-09T20:00:00Z',
  };
  const study = 'b'.repeat(64);
  render(
    <HistoryTable
      catalog={[
        { ...apple, id, source_format: 'us-equity-series' },
        {
          ...apple,
          id: study,
          source_format: 'pattern-minute',
          research_only: true,
        },
      ]}
      datasetId={id}
      busy={false}
      message=""
      select={jest.fn()}
      edit={jest.fn()}
    />,
  );
  const [, replay, research] = screen.getAllByRole('row');
  for (const [row, version] of [
    [replay, id],
    [research, study],
  ] as const) {
    expect(within(row).getByText('1m')).toBeVisible();
    expect(within(row).queryByText('Patterns →')).toBeNull();
    expect(
      within(row).getByRole('link', { name: /AAPL.*Analyze patterns/ }),
    ).toHaveAttribute('href', '/patterns?dataset=' + version);
  }
  expect(
    within(replay).getByRole('link', { name: /Backtesting/ }),
  ).toHaveAttribute('href', '/?dataset=' + id);
  expect(
    within(research).queryByRole('link', { name: /Backtesting/ }),
  ).toBeNull();
});

test('pages histories without losing the coverage of the filtered collection', () => {
  const catalog = Array.from({ length: 31 }, (_, i) => ({
    id: i.toString(16).padStart(64, '0'),
    instrument: 'TEST' + i,
    candle_count: 1,
    first_opened_at: '2020-01-01T00:00:00Z',
    last_closed_at: i === 30 ? '2025-01-01T00:00:00Z' : '2021-01-01T00:00:00Z',
    source_format: 'pattern-minute',
    research_only: true,
  }));
  render(
    <HistoryTable
      catalog={catalog}
      datasetId=""
      busy={false}
      message=""
      select={jest.fn()}
      edit={jest.fn()}
    />,
  );
  expect(screen.getByText('2025-01-01')).toBeVisible();
  expect(screen.queryByText('TEST30')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Last' }));
  expect(screen.getByText('TEST30')).toBeVisible();
  expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled();
  fireEvent.click(screen.getByRole('button', { name: 'First' }));
  expect(screen.getByText('TEST0')).toBeVisible();
});
