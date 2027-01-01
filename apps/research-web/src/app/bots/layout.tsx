'use client';

import { usePathname } from 'next/navigation';
import Script from 'next/script';
import { createElement, type ReactNode } from 'react';

export default function PaperLayout({ children }: { children: ReactNode }) {
  const access = usePathname() === '/bots/access';
  return (
    <main className="research operations-page">
      {children}
      {/* eslint-disable-next-line @next/next/no-css-tags -- Shared with the standalone panel. */}
      <link rel="stylesheet" href="/ops/site.css" precedence="operations" />
      {createElement('qtrade-bot-panel', {
        'data-token-required': '',
        'data-view': access ? 'access' : 'bots',
      })}
      <Script src="/ops/ops.js" strategy="afterInteractive" />
    </main>
  );
}
