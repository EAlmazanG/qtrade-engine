'use client';
import { schedulePoll } from './poll';
import { marketLabel, marketMatch, equities, pairs } from './market-name';
import { SymbolSearch } from './symbol-search';
import { frame, MarketSelector, preferred } from './market-selector';
import { WorkspaceViews } from './workspace-views';

import { EntryPreview } from './entry-preview';
import { FeePicker } from './fee-picker';
import { selectedFee, feeMarket, feeModel } from './fee-profiles';
import { CommissionModel } from './commission-model';
import { useLocale } from './locale';
import { type FormEvent, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { SavedRuns } from './saved-runs';
import { HistoryTable } from './history-table';
import { Parameter } from './parameter';
import { HistoryEditor, resizeHistory } from './history-editor';
import { HistoryDownload } from './history-download';
import { FeeReference } from './fee-reference';
import {
  type Dataset,
  marketCatalog,
  type Report,
  type Strategy,
  ResearchRequestError,
  datasets,
  report,
  request,
  run,
  strategies,
} from './research-contract';
import { ResearchReport } from './research-report';

const equityFormats = [
  'us-equity-session',
  'us-equity-series',
  'us-equity-daily',
];
function readFile(file: File, mode: 'base64' | 'text'): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener('load', () => {
      if (typeof reader.result !== 'string') {
        reject(new Error('Could not encode the historical file.'));
        return;
      }
      resolve(
        mode === 'base64'
          ? reader.result.slice(reader.result.indexOf(',') + 1)
          : reader.result,
      );
    });
    reader.addEventListener('error', () =>
      reject(new Error('Could not read the historical file.')),
    );
    if (mode === 'base64') reader.readAsDataURL(file);
    else reader.readAsText(file);
  });
}

const explain = (cause: unknown) =>
  cause instanceof Error ? cause.message : 'Research request failed';

export function ResearchWorkbench({
  initialRunId = '',
  newRun = false,
  initialDataset = '',
  assetsOnly = false,
  initialAction,
}: {
  initialRunId?: string;
  newRun?: boolean;
  initialDataset?: string;
  assetsOnly?: boolean;
  initialAction?: 'download' | 'file';
}) {
  const { t, language } = useLocale();
  const [editing, setEditing] = useState(
    !initialRunId && (newRun || Boolean(initialDataset)),
  );
  const [manage, setManage] = useState<Dataset | 'removed'>();
  const [extension, setExtension] = useState<{
    item: Dataset;
    period: [string, string];
  }>();
  const [downloadSymbol, setDownloadSymbol] = useState('');
  const [assetAction, setAssetAction] = useState<
    'download' | 'file' | undefined
  >(initialAction);
  const [catalog, setCatalog] = useState<Dataset[]>([]);

  const [availableStrategies, setAvailableStrategies] = useState<Strategy[]>(
    [],
  );
  const [strategy, setStrategy] = useState<Strategy>();
  const [datasetId, setDatasetId] = useState('');
  const [format, setFormat] = useState('kraken-ohlcvt');
  const [equitySymbol, setEquitySymbol] = useState('');
  const [pair, setPair] = useState('BTC/EUR');
  const [usage, setUsage] = useState('');
  const [filterFrame, setFilterFrame] = useState('');
  const [symbolQuery, setSymbolQuery] = useState('');

  const [runId, setRunId] = useState(initialRunId);
  const [runAction, setRunAction] = useState<'retry' | 'cancel'>();
  const [pollAttempt, setPollAttempt] = useState(0);
  const [result, setResult] = useState<Report>();
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [commissionModel, setCommissionModel] = useState('notional');
  const [message, setMessage] = useState(
    assetsOnly || editing ? 'Loading research catalog…' : '',
  );
  const [error, setError] = useState('');
  const [fieldError, setFieldError] = useState<{
    field: string;
    message: string;
  }>();
  const [busy, setBusy] = useState(false);
  const sizing = ['initial_cash', 'order_quantity'];
  const friction = ['costs.spread_bps', 'costs.slippage_bps'];
  const selected = catalog.find((item) => item.id === datasetId);
  const equity = equityFormats.includes(selected?.source_format ?? '');
  const market = selected && feeMarket(selected);
  const rawDaily = format === 'lean-daily';
  const equityUpload = rawDaily || equityFormats.includes(format);
  const shareCosts =
    equity && commissionModel !== 'notional'
      ? strategy?.share_cost_fields
      : undefined;
  const assessmentCosts =
    commissionModel === 'assessed'
      ? strategy?.assessment_cost_fields
      : undefined;
  const fields = shareCosts
    ? [
        ...(strategy?.fields ?? []).filter(
          (field) => field.path !== 'costs.commission_bps',
        ),
        ...shareCosts,
        ...(assessmentCosts ?? []),
      ]
    : (strategy?.fields ?? []);

  const values = fields.map((field) => [
    field.path,
    inputs[field.path] ?? field.default,
  ]);
  const costs = Object.fromEntries(
    values
      .filter(([key]) => key.startsWith('costs.'))
      .map(([key, value]) => [key.slice(6), value]),
  );
  if (shareCosts) costs.commission_bps = '0';
  const parameters = {
    ...Object.fromEntries(values.filter(([key]) => !key.includes('.'))),
    costs,
  };

  useEffect(() => {
    if (!assetsOnly) return;
    function restore() {
      const view = new URLSearchParams(location.search).get('view');
      setAssetAction(view === 'file' || view === 'download' ? view : undefined);
      setExtension(undefined);
      setError('');
      setMessage('');
    }
    window.addEventListener('popstate', restore);
    return () => window.removeEventListener('popstate', restore);
  }, [assetsOnly]);
  const needsCatalog = assetsOnly || editing;
  const loaded = useRef(false);
  useEffect(() => {
    if (!needsCatalog || loaded.current) return;
    const controller = new AbortController();
    void Promise.all([
      marketCatalog(controller.signal, assetsOnly),
      assetsOnly ? null : request('strategies', { signal: controller.signal }),
      initialDataset
        ? request('datasets/' + initialDataset, { signal: controller.signal })
        : null,
    ])
      .then(([saved, schema, pinned]) => {
        if (controller.signal.aborted) return;

        if (pinned && !saved.some((item) => item.id === initialDataset)) {
          const pinnedItem = datasets({ items: [pinned], next_cursor: null })
            .items[0];
          if (
            pinnedItem.research_only ||
            pinnedItem.source_format?.startsWith('pattern-')
          )
            throw new Error('Select a dataset');
          saved.unshift(pinnedItem);
        }
        const available = assetsOnly ? [] : strategies(schema);
        const first = available[0];
        loaded.current = true;
        setCatalog(saved);

        const defaultHistory = preferred(
          saved.filter((x) => x.instrument === saved[0]?.instrument),
        );
        setDatasetId(
          (selected) => selected || initialDataset || defaultHistory?.id || '',
        );
        setAvailableStrategies(available);
        setStrategy(first);
        setInputs(
          Object.fromEntries(
            first?.fields.map((field) => [field.path, field.default]) ?? [],
          ),
        );
        setMessage('');
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setError(explain(cause));
          setMessage('');
        }
      });
    return () => controller.abort();
  }, [assetsOnly, initialDataset, needsCatalog]);

  useEffect(() => {
    if (!runId) return;
    const controller = new AbortController();
    async function load() {
      try {
        const current = run(
          await request('runs/' + runId, { signal: controller.signal }),
        );
        if (controller.signal.aborted) return;
        if (current.id !== runId)
          throw Error('The response did not match the selected job.');
        setRunAction(
          current.status === 'completed'
            ? undefined
            : current.status === 'failed' || current.status === 'cancelled'
              ? 'retry'
              : 'cancel',
        );
        if (current.status === 'completed') {
          const payload = await request('runs/' + runId + '/report', {
            signal: controller.signal,
          });
          if (controller.signal.aborted) return;
          const saved = report(payload);
          if (saved.run_id !== runId)
            throw Error('The response did not match the selected job.');
          setResult(saved);
          setMessage('');
        } else if (current.status === 'cancelled') {
          setMessage('Backtest cancelled');
        } else if (current.status === 'failed') {
          setError(
            `Backtest failed (${current.error_code ?? 'unknown error'}).`,
          );
          setMessage('');
        } else {
          setMessage(
            current.status === 'queued'
              ? 'Backtest queued…'
              : 'Backtest running…',
          );
          schedulePoll(controller.signal, 600, load);
        }
      } catch (cause) {
        if (!controller.signal.aborted) {
          setError(explain(cause));
          setMessage('');
        }
      }
    }
    void load();
    return () => {
      controller.abort();
    };
  }, [pollAttempt, runId]);

  async function updateRun() {
    if (!runAction || !runId || busy) return;
    setBusy(true);
    setError('');
    try {
      run(await request('runs/' + runId + '/' + runAction, { method: 'POST' }));
      setRunAction(undefined);
      setPollAttempt((attempt) => attempt + 1);
    } catch (cause) {
      setError(explain(cause));
    } finally {
      setBusy(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!strategy || !datasetId) return;
    setFieldError(undefined);
    setError('');
    setBusy(true);
    try {
      const fee_profile = selectedFee(new FormData(event.currentTarget));
      const queued = run(
        await request('runs', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({
            dataset_id: datasetId,
            strategy: strategy.id,
            fee_profile,
            parameters: fee_profile
              ? { ...parameters, costs: undefined }
              : parameters,
          }),
        }),
      );
      setEditing(false);
      const url = new URL(window.location.href);
      url.search = '';
      url.searchParams.set('run', queued.id);
      window.history.replaceState(null, '', url);
      setResult(undefined);
      setMessage('');
      setRunAction(undefined);
      setRunId(queued.id);
      setPollAttempt((attempt) => attempt + 1);
    } catch (cause) {
      if (cause instanceof ResearchRequestError && cause.field) {
        setFieldError({ field: cause.field, message: cause.message });
      } else {
        setError(explain(cause));
      }
    } finally {
      setBusy(false);
    }
  }

  async function selectSaved(saved: Dataset) {
    setCatalog((items) =>
      items.some((existing) => existing.id === saved.id)
        ? items
        : [saved, ...items],
    );
    setDatasetId(saved.id);
    if (assetsOnly) window.history.replaceState(null, '', location.pathname);
    setAssetAction(undefined);
    resetFilters();
    setMessage(`${saved.instrument} · History selected`);
  }

  async function acceptHistory(saved: Dataset) {
    if (!extension) return selectSaved(saved);
    const { item, period } = extension;
    setExtension(undefined);
    try {
      const resized = await resizeHistory(item, saved.id, ...period);
      const result = datasets({ items: [resized], next_cursor: null }).items[0];
      setCatalog((items) =>
        items.some((row) => row.id === saved.id) ? items : [saved, ...items],
      );
      await selectSaved(result);
    } catch (cause) {
      await selectSaved(saved);
      setDatasetId(item.id);
      setMessage('Source saved separately. The original range is unchanged.');
      setError(explain(cause));
    }
  }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const uploadInput = form.elements.namedItem('file');
    const file =
      uploadInput instanceof HTMLInputElement
        ? uploadInput.files?.[0]
        : undefined;
    if (!file?.size) {
      setError('Choose a non-empty history file.');
      return;
    }
    const values = new FormData(form);
    const query = new URLSearchParams({
      instrument: String(values.get('instrument')).trim().toUpperCase(),
      source_format: String(values.get('format')),
    });
    setError('');
    setBusy(true);
    try {
      let item: unknown;
      if (rawDaily) {
        const manifest = values.get('manifest');
        if (!(manifest instanceof File) || !manifest.size) {
          throw new Error(
            'Choose a calendar and corporate actions JSON manifest.',
          );
        }
        if (file.size + manifest.size > 16 * 1024 * 1024) {
          throw new Error('The combined archive and manifest exceed 16 MiB.');
        }
        query.delete('source_format');
        const [archive_base64, manifestText] = await Promise.all([
          readFile(file, 'base64'),
          readFile(manifest, 'text'),
        ]);
        item = await request('datasets/import-daily?' + query, {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ archive_base64, manifest: manifestText }),
        });
      } else {
        item = await request('datasets?' + query, {
          method: 'POST',
          headers: { 'content-type': 'application/octet-stream' },
          body: file,
        });
      }
      const saved = datasets({ items: [item], next_cursor: null }).items[0];
      await acceptHistory(saved);
      form.reset();
    } catch (cause) {
      setError(explain(cause));
    } finally {
      setBusy(false);
    }
  }

  function matchesLibrary(
    x: Dataset,
    query: string,
    interval: string,
    use: string,
  ) {
    return (
      (!interval || frame(x) === interval) &&
      (!use || Boolean(x.research_only) === (use === 'patterns')) &&
      marketMatch(x.instrument, query)
    );
  }
  const filtered =
    assetsOnly && !assetAction
      ? catalog
          .filter((x) => matchesLibrary(x, symbolQuery, filterFrame, usage))
          .sort(
            (a, b) =>
              a.instrument.localeCompare(b.instrument) ||
              frame(a).localeCompare(frame(b)),
          )
      : [];
  const uniqueSymbols = [...new Set(filtered.map((x) => x.instrument))];
  const downloadQuery = symbolQuery.trim().toUpperCase();
  const filtering = Boolean(symbolQuery || filterFrame || usage);
  function resetFilters() {
    setSymbolQuery('');
    setFilterFrame('');
    setUsage('');
  }
  function filterLibrary(query: string, interval: string, use = usage) {
    setSymbolQuery(query);
    setFilterFrame(interval);
    setUsage(use);
    const matches = catalog.filter((x) =>
      matchesLibrary(x, query, interval, use),
    );
    if (!matches.length) return;
    const exact = matches.filter(
      (x) => x.instrument === query.trim().toUpperCase(),
    );
    const candidates = exact.length ? exact : matches;
    if (!candidates.some((x) => x.id === datasetId))
      setDatasetId(preferred(candidates).id);
  }
  const suggested =
    uniqueSymbols.length === 1 && downloadQuery
      ? uniqueSymbols[0]
      : /^[A-Z][A-Z0-9.-]{0,14}$/.test(downloadQuery)
        ? downloadQuery
        : '';

  function renderParameter(field: (typeof fields)[number]) {
    let unit = field.unit;
    if ((equity || market === 'spot-USD') && unit === 'EUR') unit = 'USD';
    if (field.path === 'order_quantity')
      unit = equity
        ? 'whole shares'
        : (selected?.instrument.split('/')[0] ?? unit);
    return (
      <Parameter
        key={field.path}
        name={field.path}
        label={field.label}
        unit={unit}
        value={inputs[field.path] ?? field.default}
        min={unit === 'bars' || unit === 'whole shares' ? 1 : 0}
        error={
          fieldError?.field === field.path ? fieldError.message : undefined
        }
        change={(value) => {
          setInputs((previous) => ({ ...previous, [field.path]: value }));
          if (fieldError?.field === field.path) setFieldError(undefined);
        }}
      />
    );
  }

  function assetView(action: 'file' | 'download' | undefined, symbol = '') {
    if (action === assetAction) return;
    setError('');
    setMessage('');
    setExtension(undefined);
    setDownloadSymbol(symbol);
    if (assetsOnly)
      window.history.pushState(
        null,
        '',
        location.pathname + (action ? '?view=' + action : ''),
      );
    setAssetAction(action);
  }

  function switchView(create: boolean) {
    setEditing(create);
    setRunId('');
    setRunAction(undefined);
    setResult(undefined);
    setError('');
    setMessage('');
    window.history.replaceState(null, '', create ? '/?view=new' : '/');
  }

  return (
    <div className="workbench">
      <WorkspaceViews
        name={t(assetsOnly ? 'Asset views' : 'Backtest views')}
        disabled={busy}
        views={
          assetsOnly
            ? [
                {
                  label: t('My assets'),
                  current: !assetAction,
                  open: () => assetView(undefined),
                },
                {
                  label: t('Download or sync'),
                  current: assetAction === 'download',
                  open: () => assetView('download', suggested),
                },
                {
                  label: t('Import file'),
                  current: assetAction === 'file',
                  open: () => assetView('file'),
                },
              ]
            : [
                {
                  label: t('Run history'),
                  current: !editing && !runId,
                  open: () => switchView(false),
                },
                {
                  label: t('+ New backtest'),
                  current: editing,
                  open: () => switchView(true),
                },
                ...(runId
                  ? [
                      {
                        label: t('Report'),
                        current: true,
                      },
                    ]
                  : []),
              ]
        }
      />
      {(assetsOnly || editing) && (
        <section className="editor">
          {(!assetsOnly || (!assetAction && filtered.length > 0)) && (
            <div className="market-line">
              {assetsOnly && selected && (
                <h2 className="active-history">{t('Selected history')}</h2>
              )}
              {selected ? (
                <MarketSelector
                  items={catalog}
                  selected={selected}
                  change={(id) => {
                    const next = catalog.find((x) => x.id === id);
                    if (next && feeMarket(next) !== feeMarket(selected)) {
                      setCommissionModel('notional');
                      setInputs((old) =>
                        Object.fromEntries(
                          Object.entries(old).filter(
                            ([key]) => !key.startsWith('costs.'),
                          ),
                        ),
                      );
                      setFieldError(undefined);
                    }
                    setDatasetId(id);
                    resetFilters();
                  }}
                  disabled={busy}
                />
              ) : (
                <p>{t('Select a dataset')}</p>
              )}
              {assetsOnly && selected && (
                <details className="series-details">
                  <summary>{t('History details')}</summary>
                  {selected.source_format && (
                    <p>
                      {t('Source format')} ·{' '}
                      <code>{selected.source_format}</code>
                    </p>
                  )}
                  <p>
                    {t('Coverage')} ·{' '}
                    {new Date(selected.first_opened_at).toLocaleString(
                      language,
                      { timeZone: 'UTC' },
                    )}{' '}
                    –{' '}
                    {new Date(selected.last_closed_at).toLocaleString(
                      language,
                      { timeZone: 'UTC' },
                    )}{' '}
                    UTC
                  </p>
                  <p>{t('First open to last close. Gaps may exist.')}</p>
                  <p>
                    {t('Version')} · <code>{selected.id}</code>
                  </p>
                </details>
              )}
              {assetsOnly && selected?.research_only && (
                <div className="asset-tools">
                  <small>
                    {t(
                      'Patterns only. Use a matching execution history for backtesting.',
                    )}
                  </small>
                  <Link href={'/patterns?dataset=' + selected.id}>
                    {t('Analyze patterns')} →
                  </Link>
                </div>
              )}
              {assetsOnly &&
                selected?.source_format &&
                !selected.research_only && (
                  <div className="asset-tools">
                    <Link href={'/?dataset=' + selected.id}>
                      {t('Backtesting')} →
                    </Link>
                    <Link href={'/patterns?dataset=' + selected.id}>
                      {t('Analyze patterns')} →
                    </Link>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => assetView('download', selected.instrument)}
                    >
                      {t('Sync')} {selected.instrument} ↗
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => {
                        setFormat(selected.source_format ?? 'kraken-ohlcvt');
                        if (equity) setEquitySymbol(selected.instrument);
                        else setPair(selected.instrument);
                        assetView('file');
                        requestAnimationFrame(() =>
                          document.getElementById('history-file')?.focus(),
                        );
                      }}
                    >
                      {t('Import another version')}
                    </button>
                  </div>
                )}
              {!assetsOnly && (
                <div className="market-actions">
                  <Link href="/assets">{t('Manage assets →')}</Link>
                  <button
                    aria-expanded={assetAction === 'file'}
                    type="button"
                    onClick={() =>
                      setAssetAction(
                        assetAction === 'file' ? undefined : 'file',
                      )
                    }
                  >
                    {t('Import file')}{' '}
                  </button>
                </div>
              )}
            </div>
          )}
          {extension && (
            <p className="dataset-period">
              {t('Extend')} · {marketLabel(extension.item.instrument)} ·{' '}
              {extension.period.join(' → ').replaceAll('T', ' ')}
            </p>
          )}
          {assetAction === 'download' && (
            <section className="source-action">
              <h2>{t('Download market history')}</h2>
              <HistoryDownload
                defaultSymbol={downloadSymbol}
                period={extension?.period}
                setBusy={setBusy}
                onSave={acceptHistory}
                onError={setError}
                busy={busy}
              />
            </section>
          )}
          {assetAction === 'file' && (
            <section className="source-action">
              <h2>{t('Import history')}</h2>
              <form
                onSubmit={(event) => void upload(event)}
                className="history-file-form"
              >
                <div className="field-grid">
                  <label>
                    {t('File format')}{' '}
                    <select
                      name="format"
                      value={format}
                      onChange={(event) => setFormat(event.target.value)}
                    >
                      <option value="kraken-ohlcvt">
                        {t('Kraken archive CSV')}
                      </option>
                      <option value="kraken-ohlc-rest">
                        {t('Kraken REST JSON')}
                      </option>
                      <option value="us-equity-session">
                        {t('US equity session ZIP')}{' '}
                      </option>
                      <option value="us-equity-series">
                        {t('US equity minute series ZIP')}{' '}
                      </option>
                      <option value="us-equity-daily">
                        {t('US equity daily series ZIP')}{' '}
                      </option>
                      <option value="lean-daily">
                        {t('LEAN daily ZIP + calendar')}{' '}
                      </option>
                    </select>
                  </label>
                  {equityUpload ? (
                    <SymbolSearch
                      label={t('Symbol')}
                      symbol={equitySymbol}
                      options={equities}
                      change={setEquitySymbol}
                      name="instrument"
                    />
                  ) : (
                    <label>
                      {t('Pair')}{' '}
                      <select
                        name="instrument"
                        value={pair}
                        onChange={(event) => setPair(event.target.value)}
                      >
                        {pairs.map((pair) => (
                          <option key={pair} value={pair}>
                            {marketLabel(pair)}
                          </option>
                        ))}{' '}
                      </select>
                    </label>
                  )}
                </div>
                <label>
                  {t('Historical file')}{' '}
                  <ImportFile
                    key={format}
                    name="file"
                    accept={
                      equityUpload
                        ? '.zip'
                        : format === 'kraken-ohlc-rest'
                          ? '.json'
                          : '.csv'
                    }
                  />
                </label>
                {rawDaily && (
                  <label>
                    {t('Calendar and corporate actions')}{' '}
                    <ImportFile name="manifest" accept=".json" />
                  </label>
                )}
                <button disabled={busy}>{t('Import file')}</button>
              </form>
            </section>
          )}
          {!assetsOnly && (
            <form
              onSubmit={(event) => void submit(event)}
              className="panel tuning"
            >
              <div className="section-heading">
                <h2>{t('Configure simulation')}</h2>
                <button
                  className="text-action"
                  type="button"
                  onClick={() => {
                    setInputs(
                      Object.fromEntries(
                        (strategy?.fields ?? []).map((field) => [
                          field.path,
                          field.default,
                        ]),
                      ),
                    );
                    setCommissionModel('notional');
                    setFieldError(undefined);
                  }}
                >
                  {t('Reset')}{' '}
                </button>
              </div>
              {strategy && (
                <>
                  <section aria-labelledby="strategy-rules">
                    <h3 id="strategy-rules">{t('1 · Entry and exit rules')}</h3>
                    <div className="plan-fields strategy-fields">
                      {availableStrategies.length > 1 ? (
                        <label>
                          {t('Strategy')}{' '}
                          <select
                            aria-label={t('Strategy')}
                            value={strategy.id}
                            onChange={(event) => {
                              const next = availableStrategies.find(
                                (item) => item.id === event.target.value,
                              );
                              if (!next) return;
                              setStrategy(next);
                              setInputs((previous) =>
                                Object.fromEntries(
                                  [
                                    ...next.fields,
                                    ...(next.share_cost_fields ?? []),
                                    ...(next.assessment_cost_fields ?? []),
                                  ].map((field) => [
                                    field.path,
                                    previous[field.path] ?? field.default,
                                  ]),
                                ),
                              );
                              setFieldError(undefined);
                            }}
                          >
                            {availableStrategies.map((item) => (
                              <option key={item.id} value={item.id}>
                                {t(item.name)} · v{item.version}
                              </option>
                            ))}
                          </select>
                        </label>
                      ) : (
                        <p className="strategy-name">
                          {t(strategy.name)} <span>v{strategy.version}</span>
                        </p>
                      )}
                      <div className="parameters">
                        {fields
                          .filter(
                            (field) =>
                              !field.path.startsWith('costs.') &&
                              !sizing.includes(field.path),
                          )
                          .map(renderParameter)}
                      </div>
                    </div>
                  </section>
                  <section aria-labelledby="position-size">
                    <h3 id="position-size" tabIndex={-1}>
                      {t('2 · Capital & position size')}
                    </h3>
                    <div className="plan-fields">
                      {fields
                        .filter((field) => sizing.includes(field.path))
                        .map(renderParameter)}
                    </div>
                  </section>
                  <section aria-labelledby="execution-costs">
                    <h3 id="execution-costs">{t('3 · Execution costs')}</h3>
                    <p className="reading-note">
                      {t(
                        'Choose a profile or enter costs manually. 100 bps = 1%.',
                      )}
                    </p>
                    {market && (
                      <FeePicker
                        key={market}
                        market={market}
                        costs={costs}
                        apply={(fees) => {
                          if (!fees) return;
                          setCommissionModel(feeModel(fees));
                          setInputs((old) => ({
                            ...Object.fromEntries(
                              Object.entries(old).filter(
                                ([key]) => !key.startsWith('costs.'),
                              ),
                            ),
                            ...Object.fromEntries(
                              Object.entries(fees).map(([k, v]) => [
                                'costs.' + k,
                                v,
                              ]),
                            ),
                          }));
                          setFieldError(undefined);
                        }}
                      />
                    )}
                    {equity && strategy.share_cost_fields && (
                      <CommissionModel
                        model={commissionModel}
                        assessments={!!strategy.assessment_cost_fields}
                        change={(model) => {
                          setCommissionModel(model);
                          setFieldError(undefined);
                        }}
                      />
                    )}
                    <h4>{t('Broker fees')}</h4>
                    <div className="plan-fields">
                      {fields
                        .filter(
                          (field) =>
                            field.path.startsWith('costs.') &&
                            !friction.includes(field.path),
                        )
                        .map(renderParameter)}
                    </div>
                    <h4>{t('Execution price adjustments')}</h4>
                    <div className="plan-fields">
                      {fields
                        .filter((field) => friction.includes(field.path))
                        .map(renderParameter)}
                    </div>
                    <FeeReference />
                  </section>
                </>
              )}
              <div className="launch-run">
                <div>
                  {selected && strategy && (
                    <>
                      <h3>{t('Backtest summary')}</h3>
                      <strong>
                        {marketLabel(selected.instrument)} · {t(strategy.name)}
                      </strong>
                      <small>
                        {selected.first_opened_at.slice(0, 10)} –{' '}
                        {selected.last_closed_at.slice(0, 10)} ·{' '}
                        {selected.candle_count.toLocaleString(language)}{' '}
                        {t('bars')}{' '}
                      </small>
                      <strong>{t('Estimated purchase')}</strong>
                      <EntryPreview
                        dataset={selected}
                        parameters={parameters}
                      />
                    </>
                  )}
                </div>
                <button
                  className="primary"
                  disabled={busy || !datasetId || !strategy}
                >
                  {t('Run backtest')}{' '}
                </button>
              </div>
            </form>
          )}
        </section>
      )}
      <section aria-label={t('Research results')} className="result-area">
        <div aria-live="polite" role="status">
          {t(message)}
        </div>
        {error && (
          <p className="error" role="alert">
            {t(error)}
            {runId && !runAction && (
              <button
                type="button"
                onClick={() => {
                  setError('');
                  setPollAttempt((n) => n + 1);
                }}
              >
                {t('Retry')}
              </button>
            )}
          </p>
        )}
        {runId && runAction && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void updateRun()}
          >
            {t(runAction === 'cancel' ? 'Cancel backtest' : 'Retry backtest')}
          </button>
        )}
        {assetsOnly && assetAction ? null : assetsOnly ? (
          <section className="report library">
            <div className="section-heading">
              <h2>{t('Market data library')}</h2>
              <button disabled={busy} onClick={() => setManage('removed')}>
                {t('Removed histories')}
              </button>
            </div>
            {manage && (
              <HistoryEditor
                item={manage === 'removed' ? undefined : manage}
                catalog={catalog.filter((x) => !x.research_only)}
                close={() => setManage(undefined)}
                save={selectSaved}
                remove={(id) => {
                  const rest = catalog.filter((item) => item.id !== id);
                  setCatalog(rest);
                  if (id === datasetId)
                    setDatasetId(
                      rest.find((x) =>
                        matchesLibrary(x, symbolQuery, filterFrame, usage),
                      )?.id ??
                        rest[0]?.id ??
                        '',
                    );
                  setMessage('History removed.');
                }}
                acquire={(kind, from, to) => {
                  if (manage === 'removed') return;
                  setManage(undefined);
                  const fmt = manage.source_format;
                  setFormat(
                    fmt === 'us-equity-session'
                      ? 'us-equity-series'
                      : (fmt ?? 'kraken-ohlcvt'),
                  );
                  if (fmt?.startsWith('us-equity'))
                    setEquitySymbol(manage.instrument);
                  else setPair(manage.instrument);
                  assetView(kind, manage.instrument);
                  setExtension({ item: manage, period: [from, to] });
                  window.scrollTo({ top: 0 });
                }}
              />
            )}
            <div className="asset-filter">
              <label>
                {t('Find a symbol')}
                <input
                  type="search"
                  aria-label={t('Find a symbol')}
                  placeholder={t('Symbol or name')}
                  value={symbolQuery}
                  onChange={(event) =>
                    filterLibrary(event.target.value, filterFrame)
                  }
                />
              </label>
              <label>
                {t('Timeframe')}
                <select
                  aria-label={t('Timeframe')}
                  value={filterFrame}
                  onChange={(event) =>
                    filterLibrary(symbolQuery, event.target.value)
                  }
                >
                  <option value="">{t('All timeframes')}</option>
                  {['1m', '1h', '1d']
                    .filter((unit) => catalog.some((x) => frame(x) === unit))
                    .map((frame) => (
                      <option key={frame}>{frame}</option>
                    ))}
                </select>
              </label>
              <label>
                {t('Use in')}
                <select
                  value={usage}
                  onChange={(event) =>
                    filterLibrary(symbolQuery, filterFrame, event.target.value)
                  }
                >
                  <option value="">{t('All histories')}</option>
                  <option value="backtest">{t('Backtest compatible')}</option>
                  <option value="patterns">{t('Patterns only')}</option>
                </select>
              </label>
            </div>
            <div className="library-count">
              <small role="status">
                {uniqueSymbols.length}{' '}
                {t(
                  uniqueSymbols.length === 1 ? 'Symbol' : 'Symbols',
                ).toLocaleLowerCase()}{' '}
                ·{' '}
                <span>
                  {filtered.length}{' '}
                  {t(filtered.length === 1 ? 'version' : 'versions')}
                </span>
              </small>
              {filtering && (
                <button type="button" onClick={resetFilters}>
                  {t('Clear filters')}
                </button>
              )}
            </div>
            {filtering && !filtered.length && !message && !error && (
              <p className="empty">{t('No histories match these filters.')}</p>
            )}
            {(!filtering || filtered.length > 0) &&
              (!error || filtered.length > 0) && (
                <HistoryTable
                  key={JSON.stringify([symbolQuery, filterFrame, usage])}
                  catalog={filtered}
                  datasetId={datasetId}
                  busy={busy}
                  message={message}
                  select={setDatasetId}
                  edit={setManage}
                />
              )}
          </section>
        ) : editing ? null : result ? (
          <ResearchReport key={result.run_id} report={result} />
        ) : (
          !runId && <SavedRuns />
        )}
      </section>
    </div>
  );
}

function ImportFile({
  name,
  accept,
}: {
  name: 'file' | 'manifest';
  accept: string;
}) {
  const [filename, setFilename] = useState('');
  return (
    <>
      <input
        id={'history-' + name}
        type="file"
        name={name}
        accept={accept}
        required
        onChange={(event) => setFilename(event.target.files?.[0]?.name ?? '')}
      />
      {filename && (
        <small aria-hidden="true" className="file-name">
          {filename}
        </small>
      )}
    </>
  );
}
