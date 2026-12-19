import { PageTitle } from '../locale';
import { ResearchWorkbench } from '../research-workbench';

export default function AssetsPage() {
  return (
    <main className="research">
      <header className="research-header">
        <PageTitle name="Assets" />
      </header>
      <ResearchWorkbench assetsOnly />
    </main>
  );
}
