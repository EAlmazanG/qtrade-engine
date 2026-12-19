import { fireEvent, render, screen } from '@testing-library/react';
import { FeeReference } from './fee-reference';

test('loads provider status only when expanded and keeps crypto fees off equity drafts', async () => {
  const original = global.fetch;
  global.fetch = jest.fn().mockResolvedValue({
    ok: true,
    json: async () => ({ alpaca: true, massive: false }),
  });
  try {
    render(
      <FeeReference
        dataset={{
          id: 'fixture',
          instrument: 'TEST',
          source_format: 'us-equity-daily',
          first_opened_at: '',
          last_closed_at: '',
          candle_count: 2,
        }}
        apply={jest.fn()}
      />,
    );
    expect(global.fetch).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText('Fee schedule'));
    expect(await screen.findByText('Saved for this session')).toBeVisible();
    expect(screen.getByText('Not connected')).toBeVisible();
    expect(screen.getAllByRole('link')).toHaveLength(3);
    expect(screen.queryByRole('button')).toBeNull();
  } finally {
    global.fetch = original;
  }
});
