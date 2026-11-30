import type { Metadata } from 'next';
import Script from 'next/script';
import { createElement } from 'react';

export const metadata: Metadata = { title: 'Paper operations' };

export default function BotsPage() {
  return (
    <main className="research operations-page">
      <header className="research-header">
        <h1>Paper operations</h1>
        <p className="workspace-description">
          Monitor the simulated account, control the bot and trace each
          execution.
        </p>
      </header>
      {/* eslint-disable-next-line @next/next/no-css-tags -- Shared with the standalone panel. */}
      <link rel="stylesheet" href="/ops/site.css" precedence="operations" />
      {createElement('qtrade-bot-panel', { 'data-token-required': '' })}
      <Script src="/ops/ops.js" strategy="afterInteractive" />
    </main>
  );
}
