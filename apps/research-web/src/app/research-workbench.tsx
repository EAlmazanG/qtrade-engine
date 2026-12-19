'use client';

import { CommissionModel } from './commission-model';
import { useLocale } from './locale';
import { type FormEvent, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { SavedRuns } from './saved-runs';
import { Guide } from './visual';
import { Parameter } from './parameter';
import { HistoryEditor, resizeHistory } from './history-editor';
import { HistoryDownload } from './history-download';
import { FeeReference } from './fee-reference';
import {
  type Dataset,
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
const formatLabels: Record<string, string> = {
  'kraken-ohlcvt': 'Kraken hourly',
  'kraken-ohlc-rest': 'Kraken hourly REST',
  'us-equity-session': 'US equity minute',
  'us-equity-series': 'US equity minute',
  'us-equity-daily': 'US equity daily',
  'lean-daily': 'LEAN daily ZIP + calendar',
};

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
}: {
  initialRunId?: string;
  newRun?: boolean;
  initialDataset?: string;
  assetsOnly?: boolean;
}) {
  const { t } = useLocale();
  const [editing, setEditing] = useState(
    !initialRunId && (newRun || Boolean(initialDataset)),
  );
  const [manage, setManage] = useState<Dataset | 'removed'>();
  const [extension, setExtension] = useState<{
    item: Dataset;
    period: [string, string];
  }>();
  const [downloadSymbol, setDownloadSymbol] = useState('');
  const [assetAction, setAssetAction] = useState<'download' | 'file'>();
  const [catalog, setCatalog] = useState<Dataset[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [availableStrategies, setAvailableStrategies] = useState<Strategy[]>(
    [],
  );
  const [strategy, setStrategy] = useState<Strategy>();
  const [datasetId, setDatasetId] = useState('');
  const [format, setFormat] = useState('kraken-ohlcvt');
  const [equitySymbol, setEquitySymbol] = useState('');
  const [pair, setPair] = useState('BTC/EUR');
  const [symbolQuery, setSymbolQuery] = useState('');
  const [activeSymbol, setActiveSymbol] = useState('');
  const [runId, setRunId] = useState(initialRunId);
  const [pollAttempt, setPollAttempt] = useState(0);
  const [result, setResult] = useState<Report>();
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [commissionModel, setCommissionModel] = useState('notional');
  const [message, setMessage] = useState('Loading research catalog…');
  const [error, setError] = useState('');
  const [fieldError, setFieldError] = useState<{
    field: string;
    message: string;
  }>();
  const [busy, setBusy] = useState(false);
  const sizing = ['initial_cash', 'order_quantity'];
  const friction = ['costs.spread_bps', 'costs.slippage_bps'];
  const start = Math.min(
    ...catalog.map((item) => Date.parse(item.first_opened_at)),
  );
  const end = Math.max(
    ...catalog.map((item) => Date.parse(item.last_closed_at)),
  );
  const span = end - start;
  const mostBars = Math.max(1, ...catalog.map((item) => item.candle_count));
  const selected = catalog.find((item) => item.id === datasetId);
  const equity = equityFormats.includes(selected?.source_format ?? '');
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

  useEffect(() => {
    const controller = new AbortController();
    void Promise.all([
      request('datasets', { signal: controller.signal }),
      assetsOnly ? null : request('strategies', { signal: controller.signal }),
      initialDataset
        ? request('datasets/' + initialDataset, { signal: controller.signal })
        : null,
    ])
      .then(([saved, schema, pinned]) => {
        const page = datasets(saved);
        if (pinned && !page.items.some((item) => item.id === initialDataset)) {
          page.items.unshift(
            datasets({ items: [pinned], next_cursor: null }).items[0],
          );
        }
        const available = assetsOnly ? [] : strategies(schema);
        const first = available[0];
        setCatalog(page.items);
        setNextCursor(page.next_cursor);
        setDatasetId(
          (selected) => selected || initialDataset || page.items[0]?.id || '',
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
  }, [assetsOnly, initialDataset]);

  useEffect(() => {
    if (!runId) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const current = run(
          await request('runs/' + runId, { signal: controller.signal }),
        );
        if (current.status === 'completed') {
          setResult(
            report(
              await request('runs/' + runId + '/report', {
                signal: controller.signal,
              }),
            ),
          );
          setMessage('');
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
          timer = setTimeout(() => void load(), 600);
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
      clearTimeout(timer);
    };
  }, [pollAttempt, runId]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!strategy || !datasetId) return;
    setFieldError(undefined);
    setError('');
    setBusy(true);
    const entries = fields.map((field) => [
      field.path,
      inputs[field.path] ?? field.default,
    ]);
    if (shareCosts) entries.push(['costs.commission_bps', '0']);
    const parameters = {
      ...Object.fromEntries(entries.filter(([name]) => !name.includes('.'))),
      costs: Object.fromEntries(
        entries
          .filter(([name]) => name.startsWith('costs.'))
          .map(([name, value]) => [name.slice('costs.'.length), value]),
      ),
    };
    try {
      const queued = run(
        await request('runs', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({
            dataset_id: datasetId,
            strategy: strategy.id,
            parameters,
          }),
        }),
      );
      setEditing(false);
      const url = new URL(window.location.href);
      url.search = '';
      url.searchParams.set('run', queued.id);
      window.history.replaceState(null, '', url);
      if (queued.id === runId && queued.status === 'failed') {
        setError(`Backtest failed (${queued.error_code ?? 'unknown error'}).`);
      } else if (queued.id !== runId) {
        setResult(undefined);
        setMessage('Backtest queued…');
        setRunId(queued.id);
      } else if (queued.status === 'completed') {
        setResult(report(await request('runs/' + queued.id + '/report')));
        setMessage('');
      } else {
        setPollAttempt((attempt) => attempt + 1);
      }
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
    setAssetAction(undefined);
    if (activeSymbol && !saved.instrument.startsWith(activeSymbol)) {
      const versions = datasets(
        await request(
          'datasets?symbol=' + encodeURIComponent(saved.instrument),
        ),
      );
      setCatalog(
        versions.items.some((version) => version.id === saved.id)
          ? versions.items
          : [saved, ...versions.items],
      );
      setSymbolQuery(saved.instrument);
      setActiveSymbol(saved.instrument);
      setNextCursor(versions.next_cursor);
    }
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
    if (!file?.size) return;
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

  const searchTimer = useRef<ReturnType<typeof setTimeout> | undefined>(
    undefined,
  );
  const searchRequest = useRef<AbortController | undefined>(undefined);
  useEffect(
    () => () => {
      clearTimeout(searchTimer.current);
      searchRequest.current?.abort();
    },
    [],
  );
  function search(value: string) {
    setSymbolQuery(value);
    setBusy(true);
    searchRequest.current?.abort();
    clearTimeout(searchTimer.current);
    searchTimer.current = setTimeout(
      () => void loadDatasets(value.trim().toUpperCase()),
      220,
    );
  }

  async function loadDatasets(symbol: string, cursor?: string) {
    clearTimeout(searchTimer.current);
    searchRequest.current?.abort();
    const controller = new AbortController();
    searchRequest.current = controller;
    const params = new URLSearchParams();
    if (symbol) params.set('symbol', symbol);
    if (cursor) params.set('after', cursor);
    setBusy(true);
    setError('');
    try {
      const query = params.toString();
      const page = datasets(
        await request(query ? 'datasets?' + query : 'datasets', {
          signal: controller.signal,
        }),
      );
      if (controller.signal.aborted) return;
      setCatalog((items) =>
        cursor
          ? [
              ...items,
              ...page.items.filter(
                (item) => !items.some((existing) => existing.id === item.id),
              ),
            ]
          : page.items,
      );
      if (!cursor) setDatasetId(page.items[0]?.id ?? '');
      setActiveSymbol(symbol);
      setNextCursor(page.next_cursor);
    } catch (cause) {
      if (!controller.signal.aborted) setError(explain(cause));
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  function renderParameter(field: (typeof fields)[number]) {
    let unit = field.unit;
    if (equity && unit === 'EUR') unit = 'USD';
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
    setAssetAction(action);
  }

  function switchView(create: boolean) {
    setEditing(create);
    setRunId('');
    setResult(undefined);
    setError('');
    setMessage('');
    window.history.replaceState(null, '', create ? '/?view=new' : '/');
  }

  return (
    <div className="workbench">
      <div className="run-views">
        {assetsOnly ? (
          <nav className="asset-views" aria-label={t('Asset views')}>
            <button
              type="button"
              disabled={busy}
              aria-current={!assetAction ? 'page' : undefined}
              onClick={() => assetView(undefined)}
            >
              {t('My assets')}
            </button>
            <button
              type="button"
              disabled={busy}
              aria-current={assetAction === 'download' ? 'page' : undefined}
              onClick={() =>
                assetView('download', !catalog.length ? activeSymbol : '')
              }
            >
              {t('Download or sync')}
            </button>
            <button
              type="button"
              disabled={busy}
              aria-current={assetAction === 'file' ? 'page' : undefined}
              onClick={() => assetView('file')}
            >
              {t('Import file')}
            </button>
          </nav>
        ) : (
          <>
            <nav aria-label={t('Backtest views')}>
              <button
                type="button"
                disabled={busy}
                aria-current={!editing && !runId ? 'page' : undefined}
                onClick={() => switchView(false)}
              >
                {t('Run history')}{' '}
              </button>
              <button
                type="button"
                disabled={busy}
                aria-current={editing ? 'page' : undefined}
                onClick={() => switchView(true)}
              >
                {t('+ New backtest')}{' '}
              </button>
              {runId && (
                <span aria-current="page">
                  {t('Report ·')} {runId.slice(0, 8)}
                </span>
              )}
            </nav>
          </>
        )}
      </div>
      {(assetsOnly || editing) && (
        <section className="editor">
          {(!assetsOnly || !assetAction) && (
            <div className="market-line">
              <form
                className="asset-search"
                onSubmit={(event) => {
                  event.preventDefault();
                  void loadDatasets(symbolQuery.trim().toUpperCase());
                }}
              >
                <label>
                  {t('Find a symbol')}{' '}
                  <input
                    value={symbolQuery}
                    onChange={(event) => search(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === 'Escape') search('');
                    }}
                    maxLength={16}
                    placeholder={t('SPY, AAPL, BTC/EUR')}
                  />
                </label>

                {(symbolQuery || activeSymbol) && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      setSymbolQuery('');
                      void loadDatasets('');
                    }}
                  >
                    {t('Clear')}{' '}
                  </button>
                )}
              </form>
              <label>
                {t('Dataset')}{' '}
                <select
                  value={datasetId}
                  onChange={(event) => setDatasetId(event.target.value)}
                  required
                >
                  <option value="">{t('Select a dataset')}</option>
                  {catalog.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.instrument} · {item.last_closed_at.slice(0, 10)} ·{' '}
                      {item.id.slice(0, 8)}
                    </option>
                  ))}
                </select>
              </label>
              {nextCursor && (
                <button
                  type="button"
                  onClick={() => void loadDatasets(activeSymbol, nextCursor)}
                  disabled={busy}
                >
                  {t('Load more datasets')}{' '}
                </button>
              )}
              {selected && (
                <p className="dataset-period">
                  {t(
                    formatLabels[selected.source_format ?? ''] ??
                      selected.source_format ??
                      '',
                  )}{' '}
                  · {selected.candle_count.toLocaleString()} {t('bars')} <br />
                  {selected.first_opened_at.slice(0, 10)} →{' '}
                  {selected.last_closed_at.slice(0, 10)}
                </p>
              )}

              {activeSymbol && catalog.length === 0 && (
                <p className="dataset-period">
                  {t('No saved history matches')} {activeSymbol}.
                </p>
              )}
              {assetsOnly && selected?.source_format && (
                <div className="asset-tools">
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
                <Link href="/assets">{t('Manage assets →')}</Link>
              )}
              {!assetsOnly && (
                <button
                  type="button"
                  onClick={() =>
                    setAssetAction(assetAction === 'file' ? undefined : 'file')
                  }
                >
                  {t('Import file')}{' '}
                </button>
              )}
            </div>
          )}
          {extension && (
            <p className="dataset-period">
              {t('Extend')} · {extension.item.instrument} ·{' '}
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
                    <label>
                      {t('Symbol')}{' '}
                      <input
                        name="instrument"
                        value={equitySymbol}
                        onChange={(event) =>
                          setEquitySymbol(event.target.value)
                        }
                        placeholder={t('AAPL')}
                        maxLength={15}
                        required
                      />
                    </label>
                  ) : (
                    <label>
                      {t('Pair')}{' '}
                      <select
                        name="instrument"
                        value={pair}
                        onChange={(event) => setPair(event.target.value)}
                      >
                        <option>BTC/EUR</option>
                        <option>ETH/EUR</option>
                        <option>SOL/EUR</option>
                      </select>
                    </label>
                  )}
                </div>
                <label>
                  {t('Historical file')}{' '}
                  <input
                    id="history-file"
                    name="file"
                    type="file"
                    accept={equityUpload ? '.zip' : '.csv,.json'}
                    required
                  />
                </label>
                {rawDaily && (
                  <label>
                    {t('Calendar and corporate actions')}{' '}
                    <input
                      name="manifest"
                      type="file"
                      accept=".json,application/json"
                      required
                    />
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
                  <section>
                    <h3>{t('01 · Strategy')}</h3>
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
                  </section>
                  <section>
                    <h3>{t('02 · Capital & position size')}</h3>
                    {fields
                      .filter((field) => sizing.includes(field.path))
                      .map(renderParameter)}
                  </section>
                  <section>
                    <h3>{t('03 · Broker fees')}</h3>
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
                    <div className="parameters">
                      {fields
                        .filter(
                          (field) =>
                            field.path.startsWith('costs.') &&
                            !friction.includes(field.path),
                        )
                        .map(renderParameter)}
                    </div>
                    <FeeReference
                      dataset={selected}
                      apply={(commissionBps) => {
                        setInputs((previous) => ({
                          ...previous,
                          'costs.commission_bps': commissionBps,
                        }));
                        if (fieldError?.field === 'costs.commission_bps') {
                          setFieldError(undefined);
                        }
                      }}
                    />
                  </section>
                  <section>
                    <h3>{t('04 · Spread & slippage')}</h3>
                    {fields
                      .filter((field) => friction.includes(field.path))
                      .map(renderParameter)}
                  </section>
                </>
              )}
              <div className="launch-run">
                <div>
                  {selected && strategy && (
                    <>
                      <strong>
                        {selected.instrument} · {t(strategy.name)}
                      </strong>
                      <small>
                        {selected.first_opened_at.slice(0, 10)} –{' '}
                        {selected.last_closed_at.slice(0, 10)} ·{' '}
                        {selected.candle_count.toLocaleString()}{' '}
                        {t('bars')}{' '}
                      </small>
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
          </p>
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
                catalog={catalog}
                close={() => setManage(undefined)}
                save={selectSaved}
                remove={(id) => {
                  const rest = catalog.filter((item) => item.id !== id);
                  setCatalog(rest);
                  if (id === datasetId) setDatasetId(rest[0]?.id ?? '');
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
            {span > 0 && (
              <>
                <Guide
                  title="History coverage"
                  text="First open to last close. Gaps may exist."
                />
                <div className="series-limits">
                  <span>{new Date(start).toISOString().slice(0, 10)}</span>
                  <span>
                    {catalog.length} {t('versions')}
                  </span>
                  <span>{new Date(end).toISOString().slice(0, 10)}</span>
                </div>
              </>
            )}
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>{t('Asset')}</th>
                    <th>{t('Frequency')}</th>
                    <th>{t('Coverage')}</th>
                    <th>{t('Bars')}</th>
                    <th>{t('Version')}</th>
                    <th>{t('Use in')}</th>
                  </tr>
                </thead>
                <tbody>
                  {catalog.map((item) => (
                    <tr
                      key={item.id}
                      className={item.id === datasetId ? 'selected-row' : ''}
                    >
                      <td>
                        <button
                          type="button"
                          onClick={() => setDatasetId(item.id)}
                        >
                          {item.instrument}
                        </button>
                        <button
                          className="edit-history"
                          disabled={busy}
                          aria-haspopup="dialog"
                          aria-label={
                            t('Edit history') +
                            ' ' +
                            item.instrument +
                            ' ' +
                            item.id.slice(0, 8)
                          }
                          onClick={() => {
                            setDatasetId(item.id);
                            setManage(item);
                          }}
                        >
                          {t('Edit')}
                        </button>
                      </td>
                      <td>
                        {t(
                          formatLabels[item.source_format ?? ''] ??
                            item.source_format ??
                            '',
                        )}
                      </td>
                      <td>
                        {item.first_opened_at.slice(0, 10)} –{' '}
                        {item.last_closed_at.slice(0, 10)}
                        {span > 0 && (
                          <span
                            className="track"
                            title={
                              item.first_opened_at + ' – ' + item.last_closed_at
                            }
                          >
                            <i
                              style={{
                                left:
                                  ((Date.parse(item.first_opened_at) - start) /
                                    span) *
                                    100 +
                                  '%',
                                width:
                                  ((Date.parse(item.last_closed_at) -
                                    Date.parse(item.first_opened_at)) /
                                    span) *
                                    100 +
                                  '%',
                              }}
                            />
                          </span>
                        )}
                      </td>
                      <td>
                        {item.candle_count.toLocaleString()}
                        <span className="track count">
                          <i
                            style={{
                              width: (item.candle_count / mostBars) * 100 + '%',
                            }}
                          />
                        </span>
                      </td>
                      <td>{item.id.slice(0, 8)}</td>
                      <td>
                        <Link href={'/?dataset=' + item.id}>
                          {t('Backtest →')}
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!catalog.length && !message && (
              <p className="empty">
                {t(
                  'No matching histories. Download a market or import a file.',
                )}{' '}
              </p>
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
