import { Capabilities } from '../capabilities';
import { PageTitle } from '../locale';
import { ResearchWorkbench } from '../research-workbench';

export default async function AssetsPage({
  searchParams,
}: {
  searchParams: Promise<{ view?: string }>;
}) {
  const { view } = await searchParams;
  return (
    <main className="research">
      <header className="research-header">
        <PageTitle name="Assets" />
        <Capabilities />
      </header>
      <ResearchWorkbench
        assetsOnly
        initialAction={
          view === 'download' || view === 'file' ? view : undefined
        }
      />
    </main>
  );
}
