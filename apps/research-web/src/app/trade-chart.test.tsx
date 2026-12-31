import { fireEvent, render, screen } from '@testing-library/react';
import { barAt, tradeFor, TradeChart } from './trade-chart';
import type { Fill } from './research-contract';

const stamp = (minute: number) =>
  new Date(Date.UTC(2025, 0, 1, 0, minute)).toISOString();
const points = Array.from({ length: 15 }, (_, index) => ({
  closed_at: stamp(index + 1),
  net_equity: '100',
}));
function fill(side: 'buy' | 'sell', minute: number): Fill {
  return {
    signal: { side, available_at: stamp(minute) },
    filled_at: stamp(minute),
    price: '10',
    reference_price: '10',
    quantity: '1',
    commission: '0',
    cash_after: '90',
  };
}
const entry = fill('buy', 5),
  exit = fill('sell', 8);
test('pairs either execution and separates the signal close from the execution open', () => {
  expect(tradeFor([entry, exit], 1)).toEqual({ entry, exit });
  expect(tradeFor([entry], 0)?.exit).toBeUndefined();
  expect(tradeFor([exit], 0)).toBeUndefined();
  expect(barAt(points, stamp(5), true)).toBe(4);
  expect(barAt(points, stamp(5))).toBe(5);
});
test('pans and zooms locally while preserving split prices and restoring the trade', async () => {
  const original = global.fetch;
  const fetch = jest.fn(async (path: string) => {
    const params = new URL(path, 'http://localhost').searchParams;
    const start = Number(params.get('start')),
      stop = Number(params.get('stop'));
    return {
      ok: true,
      json: async () => ({
        start,
        stop,
        step: 1,
        items: Array(stop - start).fill(['10', '12', '8', '11']),
        splits: [7],
        ...(params.get('adjusted') === 'true'
          ? { adjustments: [{ index: 7, factor: '0.5' }] }
          : {}),
      }),
    };
  });
  global.fetch = fetch as unknown as typeof global.fetch;
  try {
    render(
      <TradeChart
        trade={{ entry, exit }}
        points={points}
        runId="fixture"
        currency="USD"
      />,
    );
    const count = async () =>
      (await screen.findByRole('img')).querySelectorAll('rect').length;
    expect(await count()).toBe(11);
    expect(screen.getByRole('img').querySelectorAll('circle')).toHaveLength(2);
    expect(screen.getByText('Entry · 5.00')).toBeVisible();
    expect(screen.getByText('Exit · 10.00')).toBeVisible();
    const adjusted = screen.getByRole('slider');
    expect(fireEvent.wheel(adjusted, { ctrlKey: true, deltaY: -60 })).toBe(
      true,
    );
    fireEvent.click(screen.getByText(/Visible bars/));
    fireEvent.change(screen.getByLabelText('First bar'), {
      target: { value: '4' },
    });
    fireEvent.change(screen.getByLabelText('Last bar'), {
      target: { value: '8' },
    });
    fireEvent.click(screen.getByText('Apply'));
    expect(await count()).toBe(5);
    fireEvent.click(screen.getByText('Reset'));
    expect(await count()).toBe(11);
    for (let i = 0; i < 5; i++) fireEvent.keyDown(adjusted, { key: '+' });
    expect(await count()).toBe(3);
    fireEvent.keyDown(adjusted, { key: 'ArrowLeft', shiftKey: true });
    expect(screen.getByText('Entry · 10.00')).toBeVisible();
    fireEvent.keyDown(adjusted, { key: 'Home' });
    expect(screen.getByText('Entry · 5.00')).toBeVisible();
    fireEvent.change(screen.getByLabelText('Price basis'), {
      target: { value: 'raw' },
    });
    expect(await screen.findByText('Entry · 10.00')).toBeVisible();
    fireEvent.click(screen.getByLabelText('Candles only'));
    expect(screen.getByRole('img').querySelectorAll('circle')).toHaveLength(0);
    const chart = screen.getByRole('slider');
    fireEvent.keyDown(chart, { key: '-' });
    expect(await count()).toBe(15);
    fireEvent.keyDown(chart, { key: '+' });
    expect(await count()).toBe(11);
    fireEvent.keyDown(chart, { key: 'ArrowRight', shiftKey: true });
    expect(screen.getByText('2025-01-01 00:15')).toBeVisible();
    fireEvent.doubleClick(chart);
    expect(await count()).toBe(11);
    expect(screen.getByText('2025-01-01 00:02')).toBeVisible();
    expect(fetch).toHaveBeenCalledTimes(2);
  } finally {
    global.fetch = original;
  }
});

test('retries missing prices, inspects the selected sale and hides trade overlays', async () => {
  const original = global.fetch;
  const fetch = jest
    .fn()
    .mockRejectedValueOnce(new Error())
    .mockResolvedValue({
      ok: true,
      json: async () => ({
        start: 0,
        stop: 15,
        step: 1,
        items: points.map(() => ['10', '12', '8', '11']),
        splits: [],
      }),
    });
  global.fetch = fetch;
  try {
    render(
      <TradeChart
        trade={{ entry, exit }}
        side="sell"
        points={points}
        runId="fixture"
        currency="USD"
      />,
    );
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Historical prices unavailable',
    );
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    const chart = await screen.findByRole('slider');
    expect(chart.getAttribute('aria-valuetext')).toContain('00:09 UTC');
    fireEvent.keyDown(chart, { key: 'ArrowLeft' });
    expect(chart.getAttribute('aria-valuetext')).toContain('00:08 UTC');
    fireEvent.keyDown(chart, { key: 'Home' });
    expect(chart.getAttribute('aria-valuetext')).toContain('00:09 UTC');
    fireEvent.click(screen.getByRole('button', { name: 'Focus entry' }));
    expect(chart.getAttribute('aria-valuetext')).toContain('00:06 UTC');
    fireEvent.click(screen.getByLabelText('Candles only'));
    expect(
      screen
        .getByRole('img')
        .querySelectorAll('circle, line[stroke-dasharray="5 4"]'),
    ).toHaveLength(0);
    expect(
      screen.getByRole('img').querySelectorAll('rect').length,
    ).toBeGreaterThan(0);
    expect(fetch).toHaveBeenCalledTimes(2);
  } finally {
    global.fetch = original;
  }
});
