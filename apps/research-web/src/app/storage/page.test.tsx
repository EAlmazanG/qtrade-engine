import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import Storage from './page';
import { request } from '../research-contract';

jest.mock('../research-contract', () => ({ request: jest.fn() }));

test('preview filters protected jobs and confirms only the selected revision', async () => {
  const api = jest.mocked(request);
  const item = {
    id: 'a'.repeat(64),
    revision: 'b'.repeat(64),
    instrument: 'BTC/EUR',
    description: 'dataset',
    date: '2025-01-01T10:00:00Z',
    status: 'completed',
    blocked: null,
  };
  const locked = {
    ...item,
    id: 'c'.repeat(64),
    instrument: 'ETH/EUR',
    status: 'running',
    blocked: 'Cancel first',
  };
  api
    .mockResolvedValueOnce([item, locked])
    .mockResolvedValueOnce({ deleted: 1, pending_files: 0 })
    .mockResolvedValueOnce([locked]);
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  render(<Storage />);
  expect(await screen.findByRole('checkbox', { name: /ETH/ })).toBeDisabled();
  fireEvent.click(screen.getByText(/Select available/));
  expect(screen.getByRole('checkbox', { name: /BTC/ })).toBeChecked();
  expect(screen.getByText(/refreshing clears the selection/)).toBeVisible();
  fireEvent.change(screen.getByRole('searchbox'), {
    target: { value: 'Bitcoin' },
  });
  expect(screen.getByText(/Review deletion/)).toBeDisabled();
  fireEvent.click(screen.getByRole('checkbox'));
  fireEvent.click(screen.getByText(/Review deletion/));
  expect(screen.getByRole('dialog')).toBeVisible();
  expect(api).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByText('Delete permanently'));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  expect(api).toHaveBeenNthCalledWith(
    2,
    'storage/runs/delete',
    expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({
        revisions: { [item.id]: item.revision },
        confirm: 'delete',
      }),
    }),
  );
  expect(await screen.findByText('Selection deleted.')).toBeVisible();
  expect(screen.getByRole('searchbox')).toHaveFocus();
  expect(await screen.findByText('No matching records.')).toBeVisible();
  fireEvent.click(screen.getByText('Clear filters'));
  expect(screen.getByRole('checkbox', { name: /ETH/ })).toBeDisabled();
});

test('shows the batch boundary and distinguishes an empty inventory', async () => {
  const rows = Array.from({ length: 201 }, (_, i) => ({
    id: String(i),
    revision: 'a',
    instrument: 'TEST',
    description: 'dataset',
    date: '2025-01-01',
    status: 'completed',
    blocked: null,
  }));
  jest.mocked(request).mockResolvedValueOnce(rows).mockResolvedValueOnce([]);
  render(<Storage />);
  fireEvent.click(await screen.findByText('Select first available · 200'));
  expect(
    screen.getByRole('button', { name: 'Review deletion 200' }),
  ).toBeEnabled();
  expect(screen.getAllByRole('checkbox')[200]).toBeDisabled();
  fireEvent.click(screen.getByText('Refresh'));
  expect(await screen.findByText('No records yet.')).toBeVisible();
  expect(
    screen.getByRole('button', { name: 'Review deletion' }),
  ).toBeDisabled();
});
