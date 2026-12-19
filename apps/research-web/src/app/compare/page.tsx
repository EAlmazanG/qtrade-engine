import { PageTitle } from '../locale';
import { RunComparison } from './run-comparison';

export default async function ComparePage({
  searchParams,
}: {
  searchParams: Promise<{
    left?: string | string[];
    right?: string | string[];
  }>;
}) {
  const { left, right } = await searchParams;
  return (
    <main className="research">
      <header className="research-header">
        <PageTitle name="Compare" />
      </header>
      <RunComparison
        initialLeft={typeof left === 'string' ? left : ''}
        initialRight={typeof right === 'string' ? right : ''}
      />
    </main>
  );
}
