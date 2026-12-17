'use client';

import { type FormEvent, useEffect, useState } from 'react';
import { KrakenFeeReference } from './kraken-fee-reference';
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

const explain = (cause: unknown) =>
  cause instanceof Error ? cause.message : 'Research request failed';

export function ResearchWorkbench({
  initialRunId = '',
}: {
  initialRunId?: string;
}) {
  const [catalog, setCatalog] = useState<Dataset[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [availableStrategies, setAvailableStrategies] = useState<Strategy[]>(
    [],
  );
  const [strategy, setStrategy] = useState<Strategy>();
  const [datasetId, setDatasetId] = useState('');
  const [format, setFormat] = useState('kraken-ohlcvt');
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
  const selected = catalog.find((item) => item.id === datasetId);
  const equityFormats = ['us-equity-session', 'us-equity-series'];
  const equity = equityFormats.includes(selected?.source_format ?? '');
  const equityUpload = equityFormats.includes(format);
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
      request('strategies', { signal: controller.signal }),
    ])
      .then(([saved, schema]) => {
        const page = datasets(saved);
        const available = strategies(schema);
        const first = available[0];
        setCatalog(page.items);
        setNextCursor(page.next_cursor);
        setDatasetId((selected) => selected || page.items[0]?.id || '');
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
  }, []);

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
          setMessage('Backtest complete.');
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
      const url = new URL(window.location.href);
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
        setMessage('Backtest complete.');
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
      const item = await request('datasets?' + query, {
        method: 'POST',
        headers: { 'content-type': 'application/octet-stream' },
        body: file,
      });
      const saved = datasets({ items: [item], next_cursor: null }).items[0];
      setCatalog((items) =>
        items.some((existing) => existing.id === saved.id)
          ? items
          : [saved, ...items],
      );
      setDatasetId(saved.id);
      form.reset();
      setMessage('Dataset registered.');
    } catch (cause) {
      setError(explain(cause));
    } finally {
      setBusy(false);
    }
  }

  async function loadDatasets() {
    if (!nextCursor) return;
    setBusy(true);
    setError('');
    try {
      const page = datasets(
        await request('datasets?after=' + encodeURIComponent(nextCursor)),
      );
      setCatalog((items) => [
        ...items,
        ...page.items.filter(
          (item) => !items.some((existing) => existing.id === item.id),
        ),
      ]);
      setNextCursor(page.next_cursor);
    } catch (cause) {
      setError(explain(cause));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="workbench">
      <aside className="controls" aria-label="Backtest configuration">
        <form onSubmit={(event) => void upload(event)} className="panel">
          <h2>Register dataset</h2>
          <div className="field-grid">
            <label>
              File format
              <select
                name="format"
                value={format}
                onChange={(event) => setFormat(event.target.value)}
              >
                <option value="kraken-ohlcvt">Kraken archive CSV</option>
                <option value="kraken-ohlc-rest">Kraken REST JSON</option>
                <option value="us-equity-session">US equity session ZIP</option>
                <option value="us-equity-series">US equity series ZIP</option>
              </select>
            </label>
            {equityUpload ? (
              <label>
                Symbol
                <input
                  name="instrument"
                  placeholder="AAPL"
                  maxLength={15}
                  required
                />
              </label>
            ) : (
              <label>
                Pair
                <select name="instrument">
                  <option>BTC/EUR</option>
                  <option>ETH/EUR</option>
                  <option>SOL/EUR</option>
                </select>
              </label>
            )}
          </div>
          <label>
            Historical file
            <input
              name="file"
              type="file"
              accept={equityUpload ? '.zip' : '.csv,.json'}
              required
            />
          </label>
          <button disabled={busy}>Register file</button>
        </form>
        <form onSubmit={(event) => void submit(event)} className="panel">
          <h2>Configure backtest</h2>
          <label>
            Dataset
            <select
              value={datasetId}
              onChange={(event) => setDatasetId(event.target.value)}
              required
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
          {nextCursor && (
            <button
              type="button"
              onClick={() => void loadDatasets()}
              disabled={busy}
            >
              Load more datasets
            </button>
          )}
          {selected && (
            <p className="dataset-period">
              {selected.first_opened_at} → {selected.last_closed_at}
            </p>
          )}
          {strategy && (
            <>
              {availableStrategies.length > 1 ? (
                <label>
                  Strategy
                  <select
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
                        {item.name} · v{item.version}
                      </option>
                    ))}
                  </select>
                </label>
              ) : (
                <p className="strategy-name">
                  {strategy.name} <span>v{strategy.version}</span>
                </p>
              )}
              {equity && strategy.share_cost_fields && (
                <label>
                  Commission model
                  <select
                    value={commissionModel}
                    onChange={(event) => {
                      setCommissionModel(event.target.value);
                      setFieldError(undefined);
                    }}
                  >
                    <option value="notional">Percentage of notional</option>
                    <option value="shares">Per share with a cap</option>
                    {strategy.assessment_cost_fields && (
                      <option value="assessed">
                        Per share with sell assessments
                      </option>
                    )}
                  </select>
                </label>
              )}
              <div className="field-grid">
                {fields.map((field) => (
                  <label key={field.path}>
                    {field.label}{' '}
                    <span>
                      {equity && field.unit === 'EUR'
                        ? 'USD'
                        : equity && field.path === 'order_quantity'
                          ? 'whole shares'
                          : field.unit}
                    </span>
                    <input
                      value={inputs[field.path] ?? field.default}
                      required
                      inputMode={field.unit === 'bars' ? 'numeric' : 'decimal'}
                      aria-invalid={
                        fieldError?.field === field.path || undefined
                      }
                      aria-describedby={
                        fieldError?.field === field.path
                          ? 'parameter-error'
                          : undefined
                      }
                      onChange={(event) =>
                        setInputs({
                          ...inputs,
                          [field.path]: event.target.value,
                        })
                      }
                    />
                    {fieldError?.field === field.path && (
                      <span
                        id="parameter-error"
                        className="field-error"
                        role="alert"
                      >
                        {fieldError.message}
                      </span>
                    )}
                  </label>
                ))}
              </div>
              <KrakenFeeReference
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
            </>
          )}
          <button
            className="primary"
            disabled={busy || !datasetId || !strategy}
          >
            Run backtest
          </button>
        </form>
      </aside>
      <section aria-label="Research results" className="result-area">
        <div aria-live="polite" role="status">
          {message}
        </div>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {result ? (
          <ResearchReport report={result} />
        ) : (
          !message &&
          !error && (
            <p className="empty">
              Register a dataset and run a backtest to see its report.
            </p>
          )
        )}
      </section>
    </div>
  );
}
