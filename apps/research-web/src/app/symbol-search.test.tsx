import { fireEvent, render, screen } from '@testing-library/react';
import { SymbolSearch } from './symbol-search';

test('keeps an exact symbol ahead of prefixes and resets list position during search', () => {
  const change = jest.fn();
  render(
    <SymbolSearch
      label="Asset"
      symbol="SPY"
      options={['GOOGL', 'GOOG', 'SPY']}
      change={change}
    />,
  );
  const input = screen.getByRole('combobox');
  fireEvent.focus(input);
  const list = screen.getByRole('listbox');
  list.scrollTop = 100;
  fireEvent.change(input, { target: { value: 'goog' } });
  expect(list.scrollTop).toBe(0);
  fireEvent.keyDown(input, { key: 'Enter' });
  expect(change).toHaveBeenCalledWith('GOOG');
  fireEvent.change(input, { target: { value: 'unknown' } });
  expect(input).toHaveAttribute('aria-expanded', 'false');
  expect(screen.queryByRole('listbox')).toBeNull();
  expect(screen.getByRole('status')).toHaveTextContent('No matching assets');
  fireEvent.keyDown(input, { key: 'Escape' });
  expect(input).toHaveValue('SPY');
});
