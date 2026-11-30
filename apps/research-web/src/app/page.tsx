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
        <h1>Research workbench</h1>
        <p className="workspace-description">
          Replay a strategy on versioned historical data and inspect its
          execution.
        </p>
      </header>
      <ResearchWorkbench initialRunId={initialRunId} />
    </main>
  );
}
