import { render, screen } from '@testing-library/react';
import { EntryPreview } from './entry-preview';

const dataset = {
  id: 'a'.repeat(64),
  instrument: 'BTC/EUR',
  candle_count: 3,
  first_opened_at: '',
  last_closed_at: '',
};
const parameters = {
  initial_cash: '200',
  order_quantity: '2',
  costs: { minimum_fee: '1' },
};

test('replaces a shortfall when the cash changes and discards malformed quotes', async () => {
  const previous = global.fetch;
  const quote = {
    reference_price: '101',
    required_cash: '203',
    shortfall: '3',
  };
  const response = (value: unknown) => ({ ok: true, json: async () => value });
  const fetcher = jest
    .fn()
    .mockResolvedValueOnce(response(quote))
    .mockResolvedValueOnce(response({ ...quote, shortfall: '0' }))
    .mockResolvedValueOnce(response({}));
  global.fetch = fetcher;
  try {
    const { rerender } = render(
      <EntryPreview dataset={dataset} parameters={parameters} />,
    );
    expect(await screen.findByText('Short by 3 EUR')).toBeVisible();
    rerender(
      <EntryPreview
        dataset={dataset}
        parameters={{ ...parameters, initial_cash: '203' }}
      />,
    );
    expect(screen.queryByText('Short by 3 EUR')).toBeNull();
    expect(await screen.findByText('203 EUR')).toBeVisible();
    expect(screen.queryByText(/Short by/)).toBeNull();
    rerender(
      <EntryPreview
        dataset={dataset}
        parameters={{ ...parameters, order_quantity: '3' }}
      />,
    );
    expect(
      await screen.findByText(/Purchase estimate unavailable/),
    ).toBeVisible();
    expect(JSON.parse(fetcher.mock.calls[2][1].body)).toEqual({
      ...parameters,
      order_quantity: '3',
      dataset_id: dataset.id,
    });
  } finally {
    global.fetch = previous;
  }
});
