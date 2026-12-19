'use client';
import { useLocale } from '../locale';
import { Metric } from '../metric';
import { Bar, Guide } from '../visual';
import { SavedRuns } from '../saved-runs';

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
    (run: RunSummary) =>
      `${run.candles} bars · ${run.interval === 1440 ? 'daily' : `${run.interval} min`}`,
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
  const { t } = useLocale();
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
          {t('A · First run ID')}{' '}
          <input
            aria-label={t('First run ID')}
            placeholder={t('Choose A below or paste an ID')}
            value={left}
            onChange={(event) => setLeft(event.target.value)}
          />
        </label>
        <label>
          {t('B · Second run ID')}{' '}
          <input
            aria-label={t('Second run ID')}
            placeholder={t('Choose B below or paste an ID')}
            value={right}
            onChange={(event) => setRight(event.target.value)}
          />
        </label>
        <button className="primary" type="submit">
          {t('Compare runs')}{' '}
        </button>
      </form>
      {!result && !loading && (
        <SavedRuns
          choose={(id, side) => {
            setError('');
            if (side === 'left') setLeft(id);
            else setRight(id);
          }}
        />
      )}
      {loading && <p role="status">{t('Loading saved runs…')}</p>}
      {error && (
        <p className="error" role="alert">
          {t(error)}
        </p>
      )}
      {result && (
        <section className="report comparison-result">
          <div className="section-heading">
            <h2>{t('Run comparison')}</h2>
            <button type="button" onClick={() => setResult(undefined)}>
              {t('Choose other runs')}{' '}
            </button>
          </div>
          <p>
            {sameSample(...result)
              ? t('Same historical sample.')
              : t('Historical samples differ.')}
          </p>
          <Guide
            title="Performance profile"
            text="B minus A in percentage points for the same sample."
          />
          <div className="profiles">
            {(['netReturn', 'drawdown'] as const).map((metric) => {
              const values = result.map((run) => Number(run[metric]));
              const limit = Math.max(...values.map(Math.abs));
              return (
                <div key={metric}>
                  <strong>
                    {t(
                      metric === 'netReturn'
                        ? 'Return after costs'
                        : 'Peak-to-trough loss',
                    )}
                  </strong>
                  <small className="direction">
                    {metric === 'netReturn'
                      ? t('Higher is better')
                      : t('Lower is better')}
                  </small>
                  {values.map((value, index) => (
                    <div className="profile" key={index}>
                      <b>{index ? 'B' : 'A'}</b>
                      <Bar
                        loss={metric === 'drawdown'}
                        value={value}
                        limit={limit}
                      />
                      <span>{(value * 100).toFixed(2)}%</span>
                    </div>
                  ))}
                  {sameSample(...result) && (
                    <small>
                      B − A · {((values[1] - values[0]) * 100).toFixed(3)} pp
                    </small>
                  )}
                </div>
              );
            })}
          </div>
          <div
            className="table-scroll"
            tabIndex={0}
            role="region"
            aria-label={t('Run comparison metrics')}
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">{t('Metric')}</th>
                  {result.map((item, index) => (
                    <th scope="col" key={item.id}>
                      <Link
                        href={`/?run=${item.id}`}
                        aria-label={`${t('Open run')} ${item.id}`}
                      >
                        {index ? 'B' : 'A'} · {item.instrument} ·{' '}
                        {t(item.strategy)} v{item.strategyVersion}
                      </Link>
                      <code title={item.id}>{item.id.slice(0, 12)}</code>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map(([label, value]) => (
                  <tr key={label}>
                    <th scope="row" aria-label={t(label)}>
                      <Metric name={label} />
                    </th>
                    {result.map((item) => (
                      <td title={t(String(value(item)))} key={item.id}>
                        {t(String(value(item)))}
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
