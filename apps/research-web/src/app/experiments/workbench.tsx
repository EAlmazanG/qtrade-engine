'use client';
import { schedulePoll } from '../poll';
import { marketLabel } from '../market-name';
import { frame, MarketSelector, preferred } from '../market-selector';
import { WorkspaceViews } from '../workspace-views';

import { exactDecimal, useLocale } from '../locale';
import { type FormEvent, useEffect, useRef, useState } from 'react';

import { selectedFee, feeMarket } from '../fee-profiles';
import { FeeReference } from '../fee-reference';
import { type Dataset, marketCatalog, request } from '../research-contract';
import {
  type ExperimentReport,
  type Job,
  readJob,
  readReport,
} from './contract';
import { ExperimentHistory } from './history';
import { EntryPreview } from '../entry-preview';
import { Candidates } from './candidates';
import {
  ExecutionSummary,
  validLimits,
  WorkloadBlocker,
} from './execution-summary';
import { estimate, fitWindows } from './estimate';
import { WindowPlan } from './window-plan';
import { ExperimentResults } from './results';

const parameters = {
  initial_cash: '1000',
  order_quantity: '2',
  costs: {
    commission_bps: '50',
    minimum_fee: '1',
    spread_bps: '100',
    slippage_bps: '50',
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

export function ExperimentWorkbench({
  initialId,
  initialHistory = false,
}: {
  initialId: string;
  initialHistory?: boolean;
}) {
  const { t, language } = useLocale();
  const [catalog, setCatalog] = useState<Dataset[]>([]);

  const [dataset, setDataset] = useState('');
  const [configuration, setConfiguration] = useState(template);
  const [historyFilter, setHistoryFilter] = useState('');
  const [browsing, setBrowsing] = useState(initialHistory);
  const [id, setId] = useState(initialId);
  const [generation, setGeneration] = useState(0);
  const [job, setJob] = useState<Job>();
  const [report, setReport] = useState<ExperimentReport>();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    void marketCatalog(controller.signal)
      .then((saved) => {
        if (controller.signal.aborted) return;
        setCatalog(saved);
        const first = preferred(saved);
        setDataset(first?.id ?? '');
        if (first && first.candle_count > 100) {
          const fit = fitWindows(first.candle_count, 0, 0, 4);
          setConfiguration(
            JSON.stringify(
              {
                ...thresholdTemplate,
                windows: {
                  ...thresholdTemplate.windows,
                  ...fit,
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
    function restore() {
      const params = new URLSearchParams(location.search);
      const key = params.get('experiment');
      setBrowsing(params.get('view') === 'history');
      if (key !== null && /^[a-f0-9]{64}$/.test(key) && key !== id) {
        setReport(undefined);
        setJob(undefined);
        setId(key);
      } else if (!key && id) {
        setId('');
        setReport(undefined);
        setJob(undefined);
      }
    }
    window.addEventListener('popstate', restore);
    return () => window.removeEventListener('popstate', restore);
  }, [id]);

  useEffect(() => {
    if (!id || browsing) return;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    async function poll() {
      try {
        const next = readJob(await request('experiments/' + id, options));
        if (controller.signal.aborted) return;
        if (next.id !== id)
          throw Error('The response did not match the selected job.');
        setJob(next);
        if (next.status === 'completed') {
          const payload = await request(
            'experiments/' + id + '/report',
            options,
          );
          if (controller.signal.aborted) return;
          const saved = readReport(payload);
          if (saved.experiment_id !== id)
            throw Error('The response did not match the selected job.');
          setReport(saved);
        } else if (next.status === 'queued' || next.status === 'running') {
          schedulePoll(controller.signal, 650, poll);
        }
      } catch (cause) {
        if (!controller.signal.aborted) setError(explain(cause));
      }
    }
    void poll();
    return () => {
      controller.abort();
    };
  }, [generation, id, browsing]);

  function open(next: string) {
    const url = new URL(window.location.href);
    url.searchParams.set('experiment', next);
    url.searchParams.delete('view');
    if (browsing) window.history.pushState(null, '', url);
    else window.history.replaceState(null, '', url);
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
      const fee_profile = selectedFee(new FormData(event.currentTarget));
      if (fee_profile && isObject(config) && isObject(config.parameters))
        delete config.parameters.costs;
      const next = readJob(
        await request('experiments', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({
            dataset_id: dataset,
            configuration: config,
            fee_profile,
          }),
        }),
      );
      open(next.id);
    } catch (cause) {
      setError(explain(cause));
    } finally {
      setBusy(false);
    }
  }

  const drafts = useRef<{
    thresholds?: unknown;
    periods?: unknown;
    threshold?: unknown;
  }>({});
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
        drafts.current.thresholds = current.thresholds;
        drafts.current.threshold = parameters.threshold;
        delete next.thresholds;
        delete parameters.threshold;
        next.period_grid = drafts.current.periods ?? movingTemplate.period_grid;
        next.windows = {
          ...current.windows,
          warmup_bars: Math.max(Number(current.windows.warmup_bars) || 0, 5),
        };
      } else {
        if ('thresholds' in current) return;
        drafts.current.periods = current.period_grid;
        delete next.period_grid;
        next.thresholds =
          drafts.current.thresholds ?? thresholdTemplate.thresholds;
        parameters.threshold =
          drafts.current.threshold ?? thresholdTemplate.parameters.threshold;
      }
      setConfiguration(JSON.stringify({ ...next, parameters }, null, 2));
      setError('');
    } catch {
      setError('Correct the advanced JSON before switching strategies.');
    }
  }

  function changeDataset(next: string) {
    const target = catalog.find((x) => x.id === next);
    if (
      target &&
      selectedMarket &&
      feeMarket(target) !== feeMarket(selectedMarket)
    ) {
      try {
        const config: unknown = JSON.parse(configuration);
        if (!isObject(config) || !isObject(config.parameters)) throw Error();
        config.parameters.costs = parameters.costs;
        setConfiguration(JSON.stringify(config, null, 2));
        setError('');
      } catch {
        setError('Invalid configuration');
        return;
      }
    }
    drafts.current = {};
    setDataset(next);
  }
  async function updateJob(action: 'cancel' | 'retry') {
    setBusy(true);
    setError('');
    try {
      setJob(
        readJob(
          await request(`experiments/${id}/${action}`, { method: 'POST' }),
        ),
      );
      setGeneration((value) => value + 1);
    } catch (cause) {
      setError(explain(cause));
    } finally {
      setBusy(false);
    }
  }

  const selectedMarket = catalog.find((item) => item.id === dataset);
  const bars = selectedMarket?.candle_count ?? 0;
  const preview = estimate(configuration, bars);
  const invalidWindow =
    preview &&
    (preview.count < 2 || preview.requiredWarmup > preview.plan.warmup_bars);
  const correction = invalidWindow
    ? 'Adjust validation windows'
    : !preview?.limits || !validLimits(preview.limits)
      ? 'Correct invalid computation limits'
      : undefined;
  const blocked = Boolean(correction || preview?.exceeded);
  const position =
    preview &&
    'parameters' in preview.value &&
    isObject(preview.value.parameters)
      ? preview.value.parameters
      : undefined;
  const market = selectedMarket && feeMarket(selectedMarket);
  const active = job?.status === 'queued' || job?.status === 'running';
  return (
    <div className="study">
      <WorkspaceViews
        name={t('Experiment views')}
        disabled={busy || active}
        views={[
          {
            label: t('Experiment history'),
            current: browsing,
            open: () => {
              if (browsing) return;
              const url = new URL(location.href);
              url.searchParams.set('view', 'history');
              window.history.pushState(null, '', url);
              setBrowsing(true);
            },
          },
          {
            label: t('+ New experiment'),
            current: !id && !browsing,
            open: () => {
              setId('');
              setReport(undefined);
              setJob(undefined);
              setError('');
              setBrowsing(false);
              if (browsing || id)
                window.history.pushState(null, '', '/experiments');
            },
          },
          ...(id && !browsing ? [{ label: t('Report'), current: true }] : []),
        ]}
      />
      {browsing && (
        <ExperimentHistory
          query={historyFilter}
          setQuery={setHistoryFilter}
          catalog={catalog}
          current={job}
          open={open}
        />
      )}
      <div className="study-setup">
        {!id && !browsing && (
          <form className="study-form" onSubmit={(event) => void submit(event)}>
            <h2>{t('1 · Market and strategy')}</h2>
            {selectedMarket ? (
              <MarketSelector
                items={catalog}
                selected={selectedMarket}
                disabled={busy}
                change={changeDataset}
              />
            ) : (
              <p>
                {loading ? (
                  t('Loading…')
                ) : (
                  <a href="/assets">
                    {t('Select a series in Assets to get started.')}
                  </a>
                )}
              </p>
            )}
            <fieldset className="strategy-choice">
              <legend>{t('Strategy')}</legend>
              <div className="preset-row switcher">
                <button
                  aria-pressed={configuration.includes('"period_grid"')}
                  type="button"
                  onClick={() => selectStrategy(true)}
                >
                  {t('Moving average')}{' '}
                </button>
                <button
                  aria-pressed={configuration.includes('"thresholds"')}
                  type="button"
                  onClick={() => selectStrategy(false)}
                >
                  {t('Threshold')}{' '}
                </button>
              </div>
            </fieldset>
            <h2>{t('2 · Settings to test')}</h2>
            <Candidates
              currency={
                selectedMarket && feeMarket(selectedMarket) === 'spot-EUR'
                  ? 'EUR'
                  : 'USD'
              }
              text={configuration}
              update={setConfiguration}
            />
            {!loading && !id && dataset && preview && (
              <WindowPlan
                dataset={selectedMarket}
                key={selectedMarket && feeMarket(selectedMarket)}
                preview={preview}
                bars={bars}
                update={setConfiguration}
              >
                {' '}
                <FeeReference />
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
            {selectedMarket && (
              <section
                className="experiment-draft"
                aria-labelledby="draft-title"
              >
                <header>
                  <h2 id="draft-title">{t('Current experiment')}</h2>
                  <span>{t(busy ? 'Submitting…' : 'Draft')}</span>
                </header>
                <div className="draft-market">
                  <strong>
                    {marketLabel(selectedMarket.instrument)} ·{' '}
                    {frame(selectedMarket)}
                  </strong>
                  {preview && (
                    <span>
                      {'period_grid' in preview.value
                        ? t('Moving average')
                        : t('Threshold')}
                    </span>
                  )}
                </div>
                <small>
                  {selectedMarket.first_opened_at.slice(0, 10)} –{' '}
                  {selectedMarket.last_closed_at.slice(0, 10)} ·{' '}
                  {bars.toLocaleString(language)} {t('bars')}
                </small>
                {preview && (
                  <dl>
                    <div>
                      <dt>{t('Parameter sets')}</dt>
                      <dd>{preview.candidates}</dd>
                    </div>
                    <div>
                      <dt>{t('Validation windows')}</dt>
                      <dd>{preview.count}</dd>
                    </div>
                    <div>
                      <dt>{t('Planned simulations')}</dt>
                      <dd>{preview.replays.toLocaleString(language)}</dd>
                    </div>
                  </dl>
                )}
                {position && (
                  <div className="draft-purchase">
                    <h3>{t('Estimated purchase')}</h3>
                    {typeof position.order_quantity === 'string' &&
                      typeof position.initial_cash === 'string' && (
                        <small>
                          {t('Order quantity')}{' '}
                          {exactDecimal(position.order_quantity, language) ||
                            '—'}{' '}
                          {market === 'us'
                            ? t('shares')
                            : selectedMarket.instrument.split('/')[0]}{' '}
                          · {t('Starting cash')}{' '}
                          {exactDecimal(position.initial_cash, language) || '—'}{' '}
                          {market === 'spot-EUR' ? 'EUR' : 'USD'}
                        </small>
                      )}
                    <EntryPreview
                      dataset={selectedMarket}
                      parameters={position}
                    />
                  </div>
                )}
                {!correction && preview?.exceeded && (
                  <WorkloadBlocker
                    preview={preview}
                    update={setConfiguration}
                  />
                )}
                <footer>
                  {correction && (
                    <a
                      id="draft-blocker"
                      href={invalidWindow ? '#window-settings' : '#workload'}
                    >
                      {t(correction)}
                    </a>
                  )}
                  <button
                    className="primary"
                    disabled={busy || blocked}
                    aria-describedby={blocked ? 'draft-blocker' : undefined}
                  >
                    {t('Run experiment')}
                  </button>
                </footer>
              </section>
            )}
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
          <button
            type="button"
            disabled={busy}
            onClick={() => void updateJob('cancel')}
          >
            {t('Cancel experiment')}{' '}
          </button>
        )}
        {(job?.status === 'failed' || job?.status === 'cancelled') && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void updateJob('retry')}
          >
            {t('Retry experiment')}
          </button>
        )}
        {(error || job?.error_code) && (
          <p className="error" role="alert">
            {t(error || job?.error_code || '')}
            {error && id && !browsing && (
              <button type="button" onClick={() => open(id)}>
                {t('Retry')}
              </button>
            )}
          </p>
        )}
        {!loading && !dataset && !error && !browsing && !id && (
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
