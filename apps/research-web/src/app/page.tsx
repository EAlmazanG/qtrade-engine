import Link from 'next/link';

import { ResearchWorkbench } from './research-workbench';

export default async function HomePage({
  searchParams,
}: {
  searchParams: Promise<{ run?: string | string[] }>;
}) {
  const { run } = await searchParams;
  const initialRunId =
    typeof run === 'string' && /^[a-f0-9]{64}$/.test(run) ? run : '';
  return (
    <main className="research">
      <header className="research-header">
        <p>qtrade-engine</p>
        <h1>Research workbench</h1>
      </header>
      <p className="experiment-link">
        <Link href="/experiments">Walk-forward experiments</Link>
      </p>
      <ResearchWorkbench initialRunId={initialRunId} />
    </main>
  );
}
