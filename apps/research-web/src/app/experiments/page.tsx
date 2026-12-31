import { Capabilities } from '../capabilities';
import { PageTitle } from '../locale';
import { ExperimentWorkbench } from './workbench';

export default async function ExperimentsPage({
  searchParams,
}: {
  searchParams: Promise<{ experiment?: string | string[]; view?: string }>;
}) {
  const { experiment, view } = await searchParams;
  const initialId =
    typeof experiment === 'string' && /^[a-f0-9]{64}$/.test(experiment)
      ? experiment
      : '';
  return (
    <main className="research">
      <header className="research-header">
        <PageTitle name="Experiments" />
        <Capabilities />
      </header>
      <ExperimentWorkbench
        initialHistory={view === 'history'}
        initialId={initialId}
      />
    </main>
  );
}
