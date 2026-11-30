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
        <h1>Compare backtests</h1>
        <p>Inspect two saved runs side by side.</p>
      </header>
      <RunComparison
        initialLeft={typeof left === 'string' ? left : ''}
        initialRight={typeof right === 'string' ? right : ''}
      />
    </main>
  );
}
