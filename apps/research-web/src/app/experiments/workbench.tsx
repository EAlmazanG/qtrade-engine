'use client';

import { type FormEvent, useEffect, useState } from 'react';

import { KrakenFeeReference } from '../kraken-fee-reference';
import { type Dataset, datasets, request } from '../research-contract';
import {
  type ExperimentReport,
  type Job,
  readHistory,
  readJob,
  readReport,
} from './contract';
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
  cause instanceof Error ? cause.message : 'Experiment request failed';

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export function ExperimentWorkbench({ initialId }: { initialId: string }) {
  const [catalog, setCatalog] = useState<Dataset[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [history, setHistory] = useState<Job[]>([]);
  const [dataset, setDataset] = useState('');
  const [configuration, setConfiguration] = useState(template);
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
        setDataset(catalogPage.items[0]?.id ?? '');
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
    setGeneration((value) => value + 1);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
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

  const active = job?.status === 'queued' || job?.status === 'running';
  return (
    <div className="workbench">
      <aside className="controls" aria-label="Experiment configuration">
        <form className="panel" onSubmit={(event) => void submit(event)}>
          <h2>New experiment</h2>
          <label>
            Development dataset
            <select
              required
              value={dataset}
              onChange={(event) => setDataset(event.target.value)}
            >
              <option value="">Select a dataset</option>
              {catalog.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.instrument} · {item.candle_count} bars ·{' '}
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
              Load more datasets
            </button>
          )}
          <button
            type="button"
            onClick={() =>
              setConfiguration(JSON.stringify(movingTemplate, null, 2))
            }
          >
            Load moving average example
          </button>
          <KrakenFeeReference
            dataset={catalog.find((item) => item.id === dataset)}
            apply={applyCommission}
          />
          <label>
            Experiment configuration (JSON)
            <textarea
              className="experiment-config"
              required
              rows={20}
              value={configuration}
              onChange={(event) => setConfiguration(event.target.value)}
              spellCheck={false}
            />
          </label>
          <button className="primary" disabled={busy || !dataset}>
            Run experiment
          </button>
        </form>
        {!!history.length && (
          <div className="panel">
            <label>
              Open previous experiment
              <select
                value={id}
                onChange={(event) => {
                  if (event.target.value) open(event.target.value);
                }}
              >
                <option value="">Select an experiment</option>
                {history.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.id.slice(0, 12)}
                  </option>
                ))}
              </select>
            </label>
          </div>
        )}
      </aside>
      <section className="result-area" aria-label="Experiment results">
        <div role="status" aria-live="polite">
          {loading
            ? 'Loading experiments…'
            : job
              ? `${job.status} · ${job.completed_replays} of ${job.planned_replays} planned replays`
              : id
                ? 'Loading experiment…'
                : ''}
        </div>
        {active && (
          <button type="button" disabled={busy} onClick={() => void cancel()}>
            Cancel experiment
          </button>
        )}
        {(error || job?.error_code) && (
          <p className="error" role="alert">
            {error || job?.error_code}
          </p>
        )}
        {report && <ExperimentResults report={report} />}
        {!loading && !id && !error && (
          <p className="empty">
            Select a development dataset to compare walk-forward results.
          </p>
        )}
      </section>
    </div>
  );
}
