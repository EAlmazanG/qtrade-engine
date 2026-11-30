import Link from 'next/link';

import { ExperimentWorkbench } from './workbench';

export default async function ExperimentsPage({
  searchParams,
}: {
  searchParams: Promise<{ experiment?: string | string[] }>;
}) {
  const { experiment } = await searchParams;
  const initialId =
    typeof experiment === 'string' && /^[a-f0-9]{64}$/.test(experiment)
      ? experiment
      : '';
  return (
    <main className="research">
      <header className="research-header">
        <Link href="/">Research workbench</Link>
        <h1>Walk-forward experiments</h1>
      </header>
      <ExperimentWorkbench initialId={initialId} />
    </main>
  );
}
