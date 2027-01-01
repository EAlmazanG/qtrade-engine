import { render, screen, within } from '@testing-library/react';
import { WorkspaceNav } from './workspace-nav';

jest.mock('next/navigation', () => ({ usePathname: () => '/storage' }));

test('lists the active storage page only under Settings', () => {
  render(<WorkspaceNav />);
  const settings = screen.getByRole('group', { name: 'Settings' });
  const storage = screen.getByRole('link', { name: 'Storage' });
  expect(settings).toContainElement(storage);
  expect(storage).toHaveAttribute('href', '/storage');
  expect(storage).toHaveAttribute('aria-current', 'page');
  const market = screen.getByRole('group', { name: 'Market data' });
  expect(within(market).getAllByRole('link')).toHaveLength(2);
});
