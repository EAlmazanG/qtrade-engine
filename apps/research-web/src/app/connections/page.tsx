import type { Metadata } from 'next';
import { Connections } from './workspace';

export const metadata: Metadata = { title: 'Market data connections' };

export default function ConnectionsPage() {
  return (
    <main className="research">
      <header className="research-header">
        <h1>Market data connections</h1>
        <p className="workspace-description">
          Connect a provider and download a completed US equity session.
        </p>
      </header>
      <Connections />
    </main>
  );
}
