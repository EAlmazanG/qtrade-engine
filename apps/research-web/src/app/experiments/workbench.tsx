'use client';

import { useLocale } from '../locale';
import { type FormEvent, useEffect, useState } from 'react';

import { FeeReference } from '../fee-reference';
import { type Dataset, datasets, request } from '../research-contract';
import {
  type ExperimentReport,
  type Job,
  readHistory,
  readJob,
  readReport,
} from './contract';
import { Candidates } from './candidates';
import { ExecutionSummary } from './execution-summary';
import { estimate } from './estimate';
import { WindowPlan } from './window-plan';
import { ExperimentResults } from './results';

const parameters = {
  initial_cash: '1000',
  order_quantity: '2',
  costs: {
    commission_bps: '50',
    minimum_fee: '1',
    spread_bps: '10',
    slippage_bps: '5',
  },
};
const common = {
  rules: { minimum_fills: 2, maximum_drawdown: '0.20' },
  budget: { max_replays: 100, max_bar_work: 10_000 },
  stress: [{ name: 'double_costs', multiplier: '2' }],
};
const thresholdTemplate = {
  ...common,
  parameters: { threshold: '100', ...parameters },
  thresholds: ['100', '120', '150'],
  windows: { training_bars: 12, test_bars: 6, gap_bars: 0, warmup_bars: 0 },
};
const movingTemplate = {
  ...common,
  parameters,
  period_grid: [
    { fast_period: 2, slow_period: 4 },
    { fast_period: 3, slow_period: 6 },
  ],
  windows: { training_bars: 12, test_bars: 6, gap_bars: 1, warmup_bars: 5 },
};
const template = JSON.stringify(thresholdTemplate, null, 2);
const explain = (cause: unknown) =>
  cause instanceof SyntaxError
    ? 'Invalid configuration'
    : cause instanceof Error
      ? cause.message
      : 'Experiment request failed';

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export function ExperimentWorkbench({ initialId }: { initialId: string }) {
  const { t } = useLocale();
  const [catalog, setCatalog] = useState<Dataset[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [history, setHistory] = useState<Job[]>([]);
  const [dataset, setDataset] = useState('');
  const [configuration, setConfiguration] = useState(template);
  const [browsing, setBrowsing] = useState(false);
  const [id, setId] = useState(initialId);
  const [generation, setGeneration] = useState(0);
  const [job, setJob] = useState<Job>();
  const [report, setReport] = useState<ExperimentReport>();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal };
    void Promise.all([
      request('datasets', options),
      request('experiments', options),
    ])
      .then(([saved, previous]) => {
        const catalogPage = datasets(saved);
        setCatalog(catalogPage.items);
        setCursor(catalogPage.next_cursor);
        const first =
          catalogPage.items.find((item) => item.candle_count >= 24) ??
          catalogPage.items[0];
        setDataset(first?.id ?? '');
        if (first && first.candle_count > 100) {
          const test = Math.floor(first.candle_count / 6);
          setConfiguration(
            JSON.stringify(
              {
                ...thresholdTemplate,
                windows: {
                  ...thresholdTemplate.windows,
                  training_bars: test * 2,
                  test_bars: test,
                },
                budget: {
                  ...common.budget,
                  max_bar_work: Math.min(1000000, first.candle_count * 10),
                },
              },
              null,
              2,
            ),
          );
        }
        setHistory(readHistory(previous));
        setLoading(false);
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setError(explain(cause));
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const next = readJob(await request('experiments/' + id, options));
        setJob(next);
        setHistory((items) =>
          items.map((item) => (item.id === next.id ? next : item)),
        );
        if (next.status === 'completed') {
          setReport(
            readReport(await request('experiments/' + id + '/report', options)),
          );
        } else if (next.status === 'queued' || next.status === 'running') {
          timer = setTimeout(() => void poll(), 650);
        }
      } catch (cause) {
        if (!controller.signal.aborted) setError(explain(cause));
      }
    }
    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [generation, id]);

  function open(next: string) {
    const url = new URL(window.location.href);
    url.searchParams.set('experiment', next);
    window.history.replaceState(null, '', url);
    setError('');
    setReport(undefined);
    setJob(undefined);
    setId(next);
    setBrowsing(false);
    setGeneration((value) => value + 1);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (blocked || busy || !dataset) return;
    setError('');
    setBusy(true);
    try {
      const config: unknown = JSON.parse(configuration);
      const next = readJob(
        await request('experiments', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ dataset_id: dataset, configuration: config }),
        }),
      );
      setHistory((items) => [
        next,
        ...items.filter((item) => item.id !== next.id),
      ]);
      open(next.id);
    } catch (cause) {
      setError(explain(cause));
    } finally {
      setBusy(false);
    }
  }

  function selectStrategy(moving: boolean) {
    try {
      const current: unknown = JSON.parse(configuration);
      if (
        !isObject(current) ||
        !isObject(current.parameters) ||
        !isObject(current.windows)
      )
        throw new Error();
      const next = { ...current };
      const parameters = { ...current.parameters };
      if (moving) {
        if ('period_grid' in current) return;
        delete next.thresholds;
        delete parameters.threshold;
        next.period_grid = movingTemplate.period_grid;
        next.windows = {
          ...current.windows,
          warmup_bars: Math.max(Number(current.windows.warmup_bars) || 0, 5),
        };
      } else {
        if ('thresholds' in current) return;
        delete next.period_grid;
        next.thresholds = thresholdTemplate.thresholds;
        parameters.threshold = thresholdTemplate.parameters.threshold;
      }
      setConfiguration(JSON.stringify({ ...next, parameters }, null, 2));
      setError('');
    } catch {
      setError('Correct the advanced JSON before switching strategies.');
    }
  }

  function applyCommission(commissionBps: string) {
    try {
      const config: unknown = JSON.parse(configuration);
      if (
        !isObject(config) ||
        !isObject(config.parameters) ||
        !isObject(config.parameters.costs)
      ) {
        throw new Error('Add a parameters.costs object before applying a fee.');
      }
      config.parameters.costs.commission_bps = commissionBps;
      setConfiguration(JSON.stringify(config, null, 2));
      setError('');
    } catch (cause) {
      setError(explain(cause));
    }
  }

  async function cancel() {
    setBusy(true);
    setError('');
    try {
      setJob(
        readJob(await request(`experiments/${id}/cancel`, { method: 'POST' })),
      );
      setGeneration((value) => value + 1);
    } catch (cause) {
      setError(explain(cause));
    } finally {
      setBusy(false);
    }
  }

  async function moreDatasets() {
    setBusy(true);
    try {
      const page = datasets(
        await request('datasets?after=' + encodeURIComponent(cursor ?? '')),
      );
      setCatalog((current) => [...current, ...page.items]);
      setCursor(page.next_cursor);
    } catch (cause) {
      setError(explain(cause));
    } finally {
      setBusy(false);
    }
  }

  const selectedMarket = catalog.find((item) => item.id === dataset);
  const bars = selectedMarket?.candle_count ?? 0;
  const preview = estimate(configuration, bars);
  const blocked =
    !preview?.limits ||
    preview.exceeded ||
    preview.count < 2 ||
    preview.requiredWarmup > preview.plan.warmup_bars;
  const active = job?.status === 'queued' || job?.status === 'running';
  return (
    <div className="study">
      <div className="run-views">
        <nav aria-label={t('Experiment views')}>
          <button
            type="button"
            aria-current={!id && !browsing ? 'page' : undefined}
            disabled={busy || active}
            onClick={() => {
              setId('');
              setReport(undefined);
              setJob(undefined);
              setError('');
              setBrowsing(false);
              window.history.replaceState(null, '', '/experiments');
            }}
          >
            {t('+ New experiment')}{' '}
          </button>
          <button
            type="button"
            disabled={busy || active}
            aria-current={browsing ? 'page' : undefined}
            onClick={() => setBrowsing(true)}
          >
            {t('Experiment history')}{' '}
          </button>
          {id && !browsing && <span aria-current="page">{t('Report')}</span>}
        </nav>
      </div>
      {browsing && (
        <div className="study-history">
          {history.length
            ? history.map((item) => (
                <button
                  type="button"
                  disabled={active}
                  aria-pressed={id === item.id}
                  key={item.id}
                  onClick={() => open(item.id)}
                >
                  <code>{item.id.slice(0, 12)}</code>
                  <span>
                    {t(item.id === id && job ? job.status : item.status)}
                  </span>
                </button>
              ))
            : !loading && <p>{t('No saved experiments.')}</p>}
        </div>
      )}
      <div className="study-setup">
        {!id && !browsing && (
          <form className="study-form" onSubmit={(event) => void submit(event)}>
            <h2>{t('1 · Market and strategy')}</h2>
            <label>
              {t('Development dataset')}{' '}
              <select
                aria-label={t('Development dataset')}
                required
                value={dataset}
                onChange={(event) => setDataset(event.target.value)}
              >
                <option value="">{t('Select a dataset')}</option>
                {catalog.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.instrument} · {item.candle_count} {t('bars ·')}{' '}
                    {item.id.slice(0, 8)}
                  </option>
                ))}
              </select>
            </label>
            {cursor && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void moreDatasets()}
              >
                {t('Load more datasets')}{' '}
              </button>
            )}
            <div className="preset-row switcher">
              <button
                aria-pressed={configuration.includes('"period_grid"')}
                aria-label={t('Load moving average example')}
                type="button"
                onClick={() => selectStrategy(true)}
              >
                {t('Moving average')}{' '}
              </button>
              <button
                aria-pressed={configuration.includes('"thresholds"')}
                aria-label={t('Load threshold example')}
                type="button"
                onClick={() => selectStrategy(false)}
              >
                {t('Threshold')}{' '}
              </button>
            </div>
            <h2>{t('2 · Settings to test')}</h2>
            <Candidates text={configuration} update={setConfiguration} />
            {!loading && !id && dataset && preview && (
              <WindowPlan
                currency={
                  selectedMarket?.source_format?.startsWith('us-equity')
                    ? 'USD'
                    : 'EUR'
                }
                preview={preview}
                bars={bars}
                update={setConfiguration}
              >
                {' '}
                <FeeReference
                  dataset={selectedMarket}
                  apply={applyCommission}
                />
              </WindowPlan>
            )}
            {dataset && (
              <ExecutionSummary
                preview={preview}
                text={configuration}
                bars={bars}
                update={setConfiguration}
              />
            )}
            <div className="launch-run">
              {selectedMarket && (
                <div>
                  <strong>
                    {selectedMarket.instrument} ·{' '}
                    {configuration.includes('"period_grid"')
                      ? t('Moving average')
                      : t('Threshold')}
                  </strong>
                  <small>
                    {selectedMarket.first_opened_at.slice(0, 10)} –{' '}
                    {selectedMarket.last_closed_at.slice(0, 10)} ·{' '}
                    {selectedMarket.candle_count} {t('bars')}
                  </small>
                </div>
              )}
              <button
                className="primary"
                disabled={busy || !dataset || blocked}
              >
                {t('Run experiment')}
              </button>
            </div>
          </form>
        )}
      </div>
      <section className="result-area" aria-label={t('Experiment results')}>
        {!browsing && (
          <div role="status" aria-live="polite">
            {loading
              ? t('Loading experiments…')
              : job?.status === 'completed'
                ? [
                    t('Completed'),
                    job.completed_replays + ' ' + t('replays run'),
                    job.planned_replays > job.completed_replays
                      ? job.planned_replays -
                        job.completed_replays +
                        ' ' +
                        t('skipped')
                      : '',
                  ]
                    .filter(Boolean)
                    .join(' · ')
                : job
                  ? `${t(job.status)} · ${job.completed_replays} ${t('of')} ${job.planned_replays} ${t('planned replays')}`
                  : id
                    ? t('Loading experiment…')
                    : ''}
          </div>
        )}
        {active && job && (
          <progress
            aria-label={t('Replay progress')}
            max={job.planned_replays || 1}
            value={job.completed_replays}
          />
        )}
        {active && (
          <button type="button" disabled={busy} onClick={() => void cancel()}>
            {t('Cancel experiment')}{' '}
          </button>
        )}
        {(error || job?.error_code) && (
          <p className="error" role="alert">
            {t(error || job?.error_code || '')}
          </p>
        )}
        {!loading && !dataset && (
          <p className="empty">
            {t('Choose a dataset or')} <a href="/assets">{t('add an asset')}</a>
            .
          </p>
        )}
        {!browsing && report && (
          <ExperimentResults key={report.experiment_id} report={report} />
        )}
      </section>
    </div>
  );
}
