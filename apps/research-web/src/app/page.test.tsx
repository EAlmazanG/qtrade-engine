import { render, screen } from '@testing-library/react';

import HomePage from './page';

it('identifies the local research app and points to the reference run', () => {
  render(<HomePage />);

  expect(screen.getByRole('heading', { name: 'Investigación local' })).toBeInTheDocument();
  expect(screen.getByText('make reference')).toBeInTheDocument();
});
