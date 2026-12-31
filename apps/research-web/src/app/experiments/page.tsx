import { Capabilities } from '../capabilities';
import { PageTitle } from '../locale';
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
        <PageTitle name="Experiments" />
        <Capabilities />
      </header>
      <ExperimentWorkbench initialId={initialId} />
    </main>
  );
}
