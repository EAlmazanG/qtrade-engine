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
        <h1>Walk-forward experiments</h1>
        <p className="workspace-description">
          Compare candidates across successive training and validation windows.
        </p>
      </header>
      <ExperimentWorkbench initialId={initialId} />
    </main>
  );
}
