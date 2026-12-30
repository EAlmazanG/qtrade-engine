import { Capabilities } from './capabilities';
import { PageTitle } from './locale';
import { ResearchWorkbench } from './research-workbench';

export default async function HomePage({
  searchParams,
}: {
  searchParams: Promise<{
    run?: string | string[];
    dataset?: string;
    view?: string;
  }>;
}) {
  const { run, dataset, view } = await searchParams;
  const initialRunId =
    typeof run === 'string' && /^[a-f0-9]{64}$/.test(run) ? run : '';
  return (
    <main className="research">
      <header className="research-header">
        <PageTitle name="Backtesting" />
        <Capabilities />
      </header>
      <ResearchWorkbench
        key={initialRunId || dataset || view || 'history'}
        initialRunId={initialRunId}
        newRun={view === 'new'}
        initialDataset={
          typeof dataset === 'string' && /^[a-f0-9]{64}$/.test(dataset)
            ? dataset
            : ''
        }
      />
    </main>
  );
}
