import { fireEvent, render, screen, waitFor } from '@testing-library/react';

import { Connections } from './workspace';

test('defaults to the previous New York weekday and shows unavailable feeds', async () => {
  jest.useFakeTimers({ now: new Date('2026-11-30T16:00:00Z') });
  const originalFetch = global.fetch;
  const originalTimeout = AbortSignal.timeout;
  AbortSignal.timeout = () => new AbortController().signal;
  global.fetch = jest.fn().mockResolvedValue({
    ok: true,
    json: async () => ({ alpaca: true, massive: false }),
  });
  try {
    render(<Connections />);
    await waitFor(() =>
      expect(screen.getByLabelText('Exchange date (New York)')).toHaveValue(
        '2026-11-27',
      ),
    );
    expect(screen.getByRole('option', { name: 'Massive SIP' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Prepare ZIP' })).toBeEnabled();
    const symbols = screen.getByLabelText('Symbols');
    fireEvent.change(symbols, { target: { value: 'A B C D E F' } });
    expect(screen.getByText('Choose up to five symbols.')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Prepare ZIP' })).toBeDisabled();
    fireEvent.change(symbols, { target: { value: 'aapl, AAPL msft' } });
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        bundle: 'a'.repeat(32),
        snapshot_id: 'b'.repeat(64),
        observations: 780,
      }),
    });
    fireEvent.click(screen.getByRole('button', { name: 'Prepare ZIP' }));
    expect(
      await screen.findByRole('link', { name: /Download ZIP/ }),
    ).toHaveAttribute('href', '/api/local/history/' + 'a'.repeat(32));
    expect(global.fetch).toHaveBeenCalledWith(
      '/api/local/history',
      expect.objectContaining({
        body: JSON.stringify({
          day: '2026-11-27',
          symbols: ['AAPL', 'MSFT'],
          provider: 'alpaca',
          feed: 'iex',
        }),
      }),
    );
    fireEvent.change(symbols, { target: { value: 'IBM' } });
    expect(screen.queryByRole('link')).toBeNull();
  } finally {
    global.fetch = originalFetch;
    AbortSignal.timeout = originalTimeout;
    jest.useRealTimers();
  }
});

test('only enables credential entry after the local service recovers', async () => {
  const originalFetch = global.fetch;
  const originalTimeout = AbortSignal.timeout;
  AbortSignal.timeout = () => new AbortController().signal;
  global.fetch = jest
    .fn()
    .mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce({
      ok: true,
      json: async () => ({ alpaca: false, massive: false }),
    });
  try {
    render(<Connections />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Cannot reach');
    expect(
      screen.getByRole('button', { name: 'Connect Alpaca Paper' }),
    ).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await waitFor(() =>
      expect(
        screen.getByRole('button', { name: 'Connect Alpaca Paper' }),
      ).toBeEnabled(),
    );
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByText('Requires Alpaca Paper')).toBeVisible();
    fireEvent.click(
      screen.getByRole('button', { name: 'Connect Massive Basic' }),
    );
    expect(screen.getByLabelText('Massive API key')).toBeVisible();
    fireEvent.click(
      screen.getByRole('button', { name: 'Cancel Massive Basic' }),
    );
    expect(screen.queryByLabelText('Massive API key')).toBeNull();
  } finally {
    global.fetch = originalFetch;
    AbortSignal.timeout = originalTimeout;
  }
});

test('a lost status read after clearing credentials never replays the change', async () => {
  const originalFetch = global.fetch;
  const originalTimeout = AbortSignal.timeout;
  AbortSignal.timeout = () => new AbortController().signal;
  const status = (alpaca: boolean) => ({
    ok: true,
    json: async () => ({ alpaca, massive: false }),
  });
  const fetch = jest
    .fn()
    .mockResolvedValueOnce(status(true))
    .mockResolvedValueOnce({ ok: true, status: 204 })
    .mockRejectedValueOnce(Error('offline'))
    .mockResolvedValueOnce(status(false));
  global.fetch = fetch;
  try {
    render(<Connections />);
    fireEvent.click(await screen.findByText('Manage'));
    fireEvent.click(screen.getByText('Clear'));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Could not confirm',
    );
    expect(screen.getAllByText('Status unavailable')).toHaveLength(2);
    expect(screen.queryByText('Saved for this session')).toBeNull();
    fireEvent.click(screen.getByText('Retry'));
    expect(await screen.findAllByText('No credentials')).toHaveLength(2);
    expect(fetch.mock.calls.map(([, options]) => options.method)).toEqual([
      'GET',
      'DELETE',
      'GET',
      'GET',
    ]);
  } finally {
    global.fetch = originalFetch;
    AbortSignal.timeout = originalTimeout;
  }
});
