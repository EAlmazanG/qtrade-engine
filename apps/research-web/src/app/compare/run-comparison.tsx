'use client';
import { barInterval, marketLabel } from '../market-name';
import { useLocale } from '../locale';
import { Metric } from '../metric';
import { Bar, Guide } from '../visual';
import { SavedRuns } from '../saved-runs';

import Link from 'next/link';
import { type FormEvent, useEffect, useState } from 'react';
import { request } from '../research-contract';
import {
  changedAssumptions,
  readSummary,
  runId,
  sameSample,
  type RunSummary,
} from './run-summary';

type Choice = RunSummary | string;
function identifier(choice: Choice) {
  return typeof choice === 'string' ? choice.trim() : choice.id;
}

function invalidSide(left: Choice, right: Choice) {
  if (!runId.test(identifier(left))) return 0;
  return typeof right === 'string' ? 1 : 0;
}

function utc(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toISOString().slice(0, 19).replace('T', ' ').replace(/:00$/, '');
}

const rows = [
  [
    'Net return',
    (run: RunSummary, percent: Intl.NumberFormat) =>
      percent.format(Number(run.netReturn)),
  ],
  [
    'Max drawdown',
    (run: RunSummary, percent: Intl.NumberFormat) =>
      percent.format(Number(run.drawdown)),
  ],
  ['Net P&L', (run: RunSummary) => `${run.netPnl} ${run.currency}`],
  ['Total costs', (run: RunSummary) => `${run.totalCosts} ${run.currency}`],
  ['Executions', (run: RunSummary) => run.fills],
  ['Opening time (UTC)', (run: RunSummary) => utc(run.from)],
  ['Closing time (UTC)', (run: RunSummary) => utc(run.until)],
  [
    'Coverage',
    (run: RunSummary) =>
      `${run.candles} bars · ${run.interval === 1440 ? 'daily' : `${run.interval} min`}`,
  ],
  ['Source format', (run: RunSummary) => run.source],
  ['Dataset SHA-256', (run: RunSummary) => run.dataset],
  ['Execution model', (run: RunSummary) => run.model],
  [
    'Cost model',
    (run: RunSummary) =>
      run.costModel === undefined ? '—' : 'v' + run.costModel,
  ],
  ['Strategy parameters', (run: RunSummary) => run.strategyParameters],
  [
    'Data availability',
    (run: RunSummary) => run.availability.replaceAll('_', ' '),
  ],
  ['Starting cash', (run: RunSummary) => `${run.initialCash} ${run.currency}`],
  [
    'Order quantity',
    (run: RunSummary) => run.quantity + ' ' + run.instrument.split('/')[0],
  ],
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
  const { t, language } = useLocale();
  const percent = new Intl.NumberFormat(language, {
    style: 'percent',
    maximumFractionDigits: 4,
  });
  function display(label: string, value: string | number) {
    const text = t(String(value));
    if (
      language !== 'es' ||
      [
        'Dataset SHA-256',
        'Execution model',
        'Source format',
        'Net return',
        'Max drawdown',
      ].includes(label)
    )
      return text;
    return text.replace(/(\d)\.(?=\d)/g, '$1,');
  }
  const [left, setLeft] = useState<Choice>(initialLeft);
  const [right, setRight] = useState<Choice>(initialRight);
  const [submitted, setSubmitted] = useState([initialLeft, initialRight]);
  const [result, setResult] = useState<[RunSummary, RunSummary]>();
  const [error, setError] = useState('');
  const invalid =
    error && error !== 'Comparison failed.'
      ? invalidSide(left, right)
      : undefined;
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
      .catch(() => {
        if (!controller.signal.aborted) {
          setError('Comparison failed.');
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [submitted]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const a = identifier(left);
    const b = identifier(right);
    setResult(undefined);
    if (!runId.test(a) || !runId.test(b) || a === b) {
      document.getElementById('run-' + invalidSide(left, right))?.focus();
      setSubmitted([]);
      setLoading(false);
      setError(
        !a || (runId.test(a) && !b)
          ? 'Choose a backtest for A and B.'
          : a === b
            ? 'Choose two different backtests.'
            : 'Enter two different 64-character run IDs.',
      );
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

  const paired = result && sameSample(...result);
  const changed = result ? changedAssumptions(...result) : [];
  return (
    <div className="comparison">
      {!result && !loading && (
        <>
          <form
            id="pair-form"
            className="panel comparison-form"
            onSubmit={submit}
          >
            {([left, right] as const).map((choice, i) => {
              const set = i ? setRight : setLeft;
              return (
                <div key={i} className="comparison-choice">
                  <label htmlFor={'run-' + i}>
                    {i ? t('B · Alternative') : t('A · Reference')}
                  </label>
                  {typeof choice === 'string' ? (
                    <input
                      id={'run-' + i}
                      aria-invalid={invalid === i}
                      aria-describedby={
                        invalid === i ? 'comparison-error' : undefined
                      }
                      placeholder={t(
                        i
                          ? 'Choose B below or paste an ID'
                          : 'Choose A below or paste an ID',
                      )}
                      value={choice}
                      onChange={(event) => {
                        setError('');
                        set(event.target.value);
                      }}
                    />
                  ) : (
                    <button
                      id={'run-' + i}
                      type="button"
                      onClick={() => {
                        set(choice.id);
                        setError('');
                        requestAnimationFrame(() =>
                          document
                            .querySelector<HTMLInputElement>('#run-' + i)
                            ?.select(),
                        );
                      }}
                    >
                      <span>
                        {choice.instrument} ·{' '}
                        {t(choice.strategy.replaceAll('-', ' '))}
                        <small>
                          {choice.id.slice(0, 8)} ·{' '}
                          {percent.format(Number(choice.netReturn))}
                        </small>
                      </span>
                      <span>{t('Edit')}</span>
                    </button>
                  )}
                </div>
              );
            })}
            <button className="primary" type="submit">
              {t('Compare backtests')}
            </button>
          </form>
          {error && (
            <p className="error" id="comparison-error" role="alert">
              {t(error)}
            </p>
          )}
          <SavedRuns
            selection={[identifier(left), identifier(right)]}
            choose={(row, side) => {
              setError('');
              if (side === 'left') {
                if (identifier(right) === row.id) setRight(left);
                setLeft(row);
              } else {
                if (identifier(left) === row.id) setLeft(right);
                setRight(row);
              }
            }}
          />
          {(identifier(left) || identifier(right)) && (
            <div className="pair-action">
              <small role="status">
                {[left, right].map((choice, i) => (
                  <span key={i}>
                    {i ? 'B' : 'A'} ·{' '}
                    {typeof choice === 'string'
                      ? ''
                      : choice.instrument + ' · '}
                    {runId.test(identifier(choice))
                      ? identifier(choice).slice(0, 8)
                      : t('Choose a backtest')}
                  </span>
                ))}
              </small>
              {runId.test(identifier(left)) &&
              runId.test(identifier(right)) &&
              identifier(left) !== identifier(right) ? (
                <button type="submit" form="pair-form">
                  {t('Compare backtests')} →
                </button>
              ) : (
                <a href="#pair-form">{t('Edit selection')} ↑</a>
              )}
            </div>
          )}
        </>
      )}
      {loading && <p role="status">{t('Loading saved runs…')}</p>}
      {result && (
        <section className="report comparison-result">
          <div className="section-heading">
            <h2>{t('Run comparison')}</h2>
            <button
              type="button"
              onClick={() => {
                setLeft(result[0]);
                setRight(result[1]);
                setResult(undefined);
                requestAnimationFrame(() =>
                  document.getElementById('run-0')?.focus(),
                );
                setSubmitted([]);
                const url = new URL(window.location.href);
                url.searchParams.delete('left');
                url.searchParams.delete('right');
                window.history.replaceState(null, '', url);
              }}
            >
              {t('Choose other runs')}{' '}
            </button>
          </div>
          <p>
            {paired
              ? t('Same historical sample.')
              : t('Historical samples differ.')}
            {changed.length === 0 &&
              paired &&
              (result[0].costModel === undefined
                ? ' ' + t('Cost model version unavailable.')
                : ' ' + t('Same execution and sizing assumptions.'))}
          </p>
          <div className="assumptions">
            {result.map((item, i) => (
              <div key={item.id}>
                <strong>
                  {i ? 'B' : 'A'} · {item.instrument} ·{' '}
                  {t(item.strategy.replaceAll('-', ' '))} v
                  {item.strategyVersion}
                </strong>
                <small>
                  {item.id.slice(0, 8)} ·{' '}
                  {display('Strategy parameters', item.strategyParameters)}
                </small>
                {!paired && (
                  <small>
                    {utc(item.from)} – {utc(item.until)} UTC ·{' '}
                    {barInterval(item.interval)} · {item.dataset.slice(0, 8)}
                  </small>
                )}
              </div>
            ))}
          </div>
          {changed.length > 0 && (
            <div className="changed-values">
              <strong>{t('Changed assumptions')}</strong>
              {rows
                .filter(([label]) => changed.some((name) => name === label))
                .map(([label, value]) => (
                  <div key={label}>
                    <span>{t(label)}</span>
                    {result.map((item, i) => (
                      <span key={item.id}>
                        {i ? 'B' : 'A'} ·{' '}
                        <span>{display(label, value(item, percent))}</span>
                      </span>
                    ))}
                  </div>
                ))}
            </div>
          )}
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
                      <span>{percent.format(value)}</span>
                    </div>
                  ))}
                  {paired && (
                    <small>
                      B − A ·{' '}
                      {((values[1] - values[0]) * 100).toLocaleString(
                        language,
                        { maximumFractionDigits: 3 },
                      )}{' '}
                      pp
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
                        {index ? 'B' : 'A'} · {marketLabel(item.instrument)} ·{' '}
                        {t(item.strategy.replaceAll('-', ' '))} v
                        {item.strategyVersion}
                      </Link>
                      <code title={item.id}>{item.id.slice(0, 12)}</code>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows
                  .filter(
                    ([label, value]) =>
                      !changed.some((name) => name === label) &&
                      label !== 'Dataset SHA-256' &&
                      (![
                        'Source format',
                        'Execution model',
                        'Cost model',
                        'Data availability',
                      ].includes(label) ||
                        value(result[0], percent) !==
                          value(result[1], percent)),
                  )
                  .map(([label, value]) => (
                    <tr key={label}>
                      <th scope="row" aria-label={t(label)}>
                        <Metric name={label} />
                      </th>
                      {result.map((item) => (
                        <td
                          title={display(label, value(item, percent))}
                          key={item.id}
                        >
                          {display(label, value(item, percent))}
                        </td>
                      ))}
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          <details className="provenance">
            <summary>{t('Data and execution details')}</summary>
            {result.map((item, i) => (
              <div key={item.id}>
                <strong>
                  {i ? 'B' : 'A'} · {item.instrument}
                </strong>
                {rows
                  .filter(([label]) =>
                    [
                      'Dataset SHA-256',
                      'Source format',
                      'Execution model',
                      'Cost model',
                      'Data availability',
                    ].includes(label),
                  )
                  .map(([label, value]) => (
                    <p key={label}>
                      {t(label)} ·{' '}
                      <code>{display(label, value(item, percent))}</code>
                    </p>
                  ))}
              </div>
            ))}
          </details>
        </section>
      )}
    </div>
  );
}
