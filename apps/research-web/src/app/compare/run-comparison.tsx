'use client';

import Link from 'next/link';
import { type FormEvent, useEffect, useState } from 'react';
import { request } from '../research-contract';
import { readSummary, runId, sameSample, type RunSummary } from './run-summary';

const percent = new Intl.NumberFormat('en', {
  style: 'percent',
  maximumFractionDigits: 4,
});

const rows = [
  ['Net return', (run: RunSummary) => percent.format(Number(run.netReturn))],
  ['Max drawdown', (run: RunSummary) => percent.format(Number(run.drawdown))],
  ['Net P&L', (run: RunSummary) => `${run.netPnl} ${run.currency}`],
  ['Total costs', (run: RunSummary) => `${run.totalCosts} ${run.currency}`],
  ['Executions', (run: RunSummary) => run.fills],
  ['Opening time (UTC)', (run: RunSummary) => run.from],
  ['Closing time (UTC)', (run: RunSummary) => run.until],
  [
    'Coverage',
    (run: RunSummary) => `${run.candles} bars · ${run.interval} min`,
  ],
  ['Source format', (run: RunSummary) => run.source],
  ['Dataset SHA-256', (run: RunSummary) => run.dataset],
  ['Execution model', (run: RunSummary) => run.model],
  ['Strategy parameters', (run: RunSummary) => run.strategyParameters],
  [
    'Data availability',
    (run: RunSummary) => run.availability.replaceAll('_', ' '),
  ],
  ['Starting cash', (run: RunSummary) => `${run.initialCash} ${run.currency}`],
  ['Order quantity', (run: RunSummary) => run.quantity],
  ['Commission', (run: RunSummary) => run.commission],
  ['Sell assessments', (run: RunSummary) => run.sellAssessments ?? '—'],
  ['Minimum fee', (run: RunSummary) => `${run.minimum} ${run.currency}`],
  ['Spread', (run: RunSummary) => `${run.spread} bps`],
  ['Slippage per side', (run: RunSummary) => `${run.slippage} bps`],
] as const;

export function RunComparison({
  initialLeft,
  initialRight,
}: {
  initialLeft: string;
  initialRight: string;
}) {
  const [left, setLeft] = useState(initialLeft);
  const [right, setRight] = useState(initialRight);
  const [submitted, setSubmitted] = useState([initialLeft, initialRight]);
  const [result, setResult] = useState<[RunSummary, RunSummary]>();
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(
    runId.test(initialLeft) &&
      runId.test(initialRight) &&
      initialLeft !== initialRight,
  );

  useEffect(() => {
    const [a, b] = submitted;
    if (!runId.test(a) || !runId.test(b) || a === b) return;
    const controller = new AbortController();
    async function read(id: string) {
      return readSummary(
        await request(`runs/${id}/summary`, { signal: controller.signal }),
        id,
      );
    }
    void Promise.all([read(a), read(b)])
      .then((pair) => {
        if (!controller.signal.aborted) {
          setResult(pair);
          setLoading(false);
        }
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setError(
            cause instanceof Error ? cause.message : 'Comparison failed.',
          );
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [submitted]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const a = left.trim();
    const b = right.trim();
    setResult(undefined);
    if (!runId.test(a) || !runId.test(b) || a === b) {
      setSubmitted([]);
      setLoading(false);
      setError('Enter two different 64-character run IDs.');
      return;
    }
    const url = new URL(window.location.href);
    url.searchParams.set('left', a);
    url.searchParams.set('right', b);
    window.history.replaceState(null, '', url);
    setError('');
    setLoading(true);
    setSubmitted([a, b]);
  }

  return (
    <div className="comparison">
      <form className="panel comparison-form" onSubmit={submit}>
        <label>
          First run ID
          <input
            value={left}
            onChange={(event) => setLeft(event.target.value)}
          />
        </label>
        <label>
          Second run ID
          <input
            value={right}
            onChange={(event) => setRight(event.target.value)}
          />
        </label>
        <button className="primary" type="submit">
          Compare runs
        </button>
      </form>
      {loading && <p role="status">Loading saved runs…</p>}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {result && (
        <section className="report comparison-result">
          <h2>Run comparison</h2>
          <p>
            {sameSample(...result)
              ? 'Same historical sample. Check strategy, capital and costs below.'
              : 'Historical samples differ. Read these results in their own market, period and currency.'}
          </p>
          <div
            className="table-scroll"
            tabIndex={0}
            role="region"
            aria-label="Run comparison metrics"
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">Metric</th>
                  {result.map((item) => (
                    <th scope="col" key={item.id}>
                      <Link
                        href={`/?run=${item.id}`}
                        aria-label={`Open run ${item.id}`}
                      >
                        {item.instrument} · {item.strategy} v
                        {item.strategyVersion}
                      </Link>
                      <code title={item.id}>{item.id.slice(0, 12)}</code>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map(([label, value]) => (
                  <tr key={label}>
                    <th scope="row">{label}</th>
                    {result.map((item) => (
                      <td title={String(value(item))} key={item.id}>
                        {value(item)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
