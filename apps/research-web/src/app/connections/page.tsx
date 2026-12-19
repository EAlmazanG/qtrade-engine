import { PageTitle } from '../locale';
import type { Metadata } from 'next';
import { Connections } from './workspace';

export const metadata: Metadata = { title: 'Market data connections' };

export default function ConnectionsPage() {
  return (
    <main className="research">
      <header className="research-header">
        <PageTitle name="Connections" />
      </header>
      <Connections />
    </main>
  );
}
