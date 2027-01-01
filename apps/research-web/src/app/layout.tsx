import { FeeMigration } from './fee-migration';
import { LocaleProvider } from './locale';
import type { Metadata } from 'next';
import type { ReactNode } from 'react';

import { WorkspaceNav } from './workspace-nav';

import './globals.css';
import './theme.css';

export const metadata: Metadata = {
  title: { default: 'qtrade-engine', template: '%s | qtrade-engine' },
  description: 'Local quantitative research and paper operations',
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <LocaleProvider>
          <FeeMigration />
          <WorkspaceNav />
          {children}
        </LocaleProvider>
      </body>
    </html>
  );
}
