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
    global.fetch = jest
      .fn()
      .mockResolvedValue({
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
