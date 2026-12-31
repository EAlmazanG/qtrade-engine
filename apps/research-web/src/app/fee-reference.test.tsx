import { fireEvent, render, screen } from '@testing-library/react';
import { FeeReference } from './fee-reference';

test('loads provider status only when expanded and separates data plans from execution', async () => {
  const original = global.fetch;
  global.fetch = jest.fn().mockResolvedValue({
    ok: true,
    json: async () => ({ alpaca: true, massive: false }),
  });
  try {
    render(<FeeReference />);
    expect(global.fetch).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText('Trading fees and data plans'));
    expect(await screen.findByText('Saved for this session')).toBeVisible();
    expect(screen.getByText('Not connected')).toBeVisible();
    expect(screen.getAllByRole('link')).toHaveLength(4);
    expect(screen.queryByRole('button')).toBeNull();
  } finally {
    global.fetch = original;
  }
});
