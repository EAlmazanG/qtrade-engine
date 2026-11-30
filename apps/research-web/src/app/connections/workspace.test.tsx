import { render, screen, waitFor } from '@testing-library/react';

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
    expect(
      screen.getByRole('button', { name: 'Download session' }),
    ).toBeEnabled();
  } finally {
    global.fetch = originalFetch;
    AbortSignal.timeout = originalTimeout;
    jest.useRealTimers();
  }
});
