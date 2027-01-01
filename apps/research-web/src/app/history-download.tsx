'use client';

import { marketLabel, equities, pairs } from './market-name';
import { SymbolSearch } from './symbol-search';
import { useLocale } from './locale';
import Link from 'next/link';
import { readStatus, type ConnectionStatus } from './connections/providers';
import { type FormEvent, useState, useEffect } from 'react';
import { type Dataset, datasets, request } from './research-contract';

const sources = [
  ['alpaca-iex', 'Alpaca IEX'],
  ['alpaca-sip', 'Alpaca SIP'],
  ['massive-sip', 'Massive SIP'],
  ['kraken', 'Kraken Spot'],
] as const;

export function HistoryDownload({
  defaultSymbol,
  period,
  onSave,
  onError,
  busy,
  setBusy,
}: {
  defaultSymbol?: string;
  period?: string[];
  onSave: (dataset: Dataset) => Promise<void>;
  onError: (message: string) => void;
  busy: boolean;
  setBusy: (busy: boolean) => void;
}) {
  const { t } = useLocale();
  const [source, setSource] = useState(
    defaultSymbol?.includes('/') ? 'kraken' : 'alpaca-iex',
  );
  const [ticker, setTicker] = useState(
    defaultSymbol?.includes('/') ? '' : (defaultSymbol ?? ''),
  );
  const unavailablePair =
    defaultSymbol?.includes('/') && !pairs.includes(defaultSymbol);
  const [pending, setPending] = useState(false);
  const kraken = source === 'kraken';
  const unavailable = pending || busy;
  const [connections, setConnections] = useState<ConnectionStatus>();
  const [start, setStart] = useState(period?.[0] ?? '');
  const [end, setEnd] = useState(period?.[1] ?? '');
  const days = (Date.parse(end) - Date.parse(start)) / 86400000 + 1;
  const invalidRange = !kraken && (days < 1 || days > 31);
  const missing =
    !kraken &&
    connections &&
    (!connections.alpaca || (source === 'massive-sip' && !connections.massive));
  useEffect(() => {
    const controller = new AbortController();
    let revision = 0;
    async function refresh() {
      const attempt = ++revision;
      try {
        const response = await fetch('/api/local/connections', {
          cache: 'no-store',
          signal: controller.signal,
        });
        if (!response.ok) throw Error();
        const status = readStatus(await response.json());
        if (!controller.signal.aborted && revision === attempt)
          setConnections(status);
      } catch {
        if (!controller.signal.aborted && revision === attempt)
          setConnections(undefined);
      }
    }
    void refresh();
    window.addEventListener('focus', refresh);
    return () => {
      controller.abort();
      window.removeEventListener('focus', refresh);
    };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (unavailable || invalidRange || missing) return;
    const form = new FormData(event.currentTarget);
    const symbol = String(form.get('symbol')).trim().toUpperCase();
    setPending(true);
    setBusy(true);
    onError('');
    try {
      const file = form.get('actions');
      const actions: unknown =
        file instanceof File && file.size
          ? JSON.parse(await file.text())
          : undefined;
      const response = await fetch('/api/local/research-history', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
          source,
          symbol,
          ...(!kraken && {
            start: form.get('start'),
            end: form.get('end'),
            actions,
            confirmed_no_actions: form.has('no-actions'),
          }),
        }),
      });
      if (!response.ok) {
        const problem: unknown = await response.json().catch(() => undefined);
        if (problem && typeof problem === 'object') {
          if ('detail' in problem && typeof problem.detail === 'string') {
            throw new Error(problem.detail);
          }
          if ('error' in problem && typeof problem.error === 'string') {
            throw new Error(problem.error);
          }
        }
        throw new Error(`History download failed (${response.status}).`);
      }
      const parameters = new URLSearchParams({
        instrument: symbol,
        source_format: kraken ? 'kraken-ohlc-rest' : 'us-equity-series',
      });
      const stored = await request('datasets?' + parameters, {
        method: 'POST',
        headers: { 'content-type': 'application/octet-stream' },
        body: await response.blob(),
      });
      await onSave(datasets({ items: [stored], next_cursor: null }).items[0]);
    } catch (failure) {
      onError(
        failure instanceof Error ? failure.message : 'History download failed.',
      );
    } finally {
      setPending(false);
      setBusy(false);
    }
  }

  return (
    <form
      className="history-file-form"
      onSubmit={(event) => void submit(event)}
    >
      {defaultSymbol && (
        <p className="sync-note">{t('Existing versions are preserved.')}</p>
      )}
      <div className="field-grid">
        <label>
          {t('Market source')}{' '}
          <select
            aria-label={t('Market source')}
            value={source}
            onChange={(event) => {
              setSource(event.target.value);
              onError('');
            }}
            disabled={unavailable}
          >
            {sources.map(([id, name]) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
        </label>
        {kraken ? (
          <label>
            {t('Market pair')}{' '}
            <select
              aria-label={t('Market pair')}
              name="symbol"
              required
              defaultValue={
                unavailablePair
                  ? ''
                  : defaultSymbol?.includes('/')
                    ? defaultSymbol
                    : 'BTC/EUR'
              }
              disabled={unavailable}
            >
              {unavailablePair && (
                <option value="" disabled>
                  {marketLabel(defaultSymbol)} ·{' '}
                  {t('Unavailable from this source')}
                </option>
              )}
              {pairs.map((pair) => (
                <option key={pair} value={pair}>
                  {marketLabel(pair)}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <SymbolSearch
            label={t('Market symbol')}
            symbol={ticker}
            options={equities}
            change={setTicker}
            name="symbol"
            disabled={unavailable}
          />
        )}
      </div>
      {kraken ? (
        <p className="dataset-period">
          {t('Latest closed hourly bars available from Kraken.')}{' '}
        </p>
      ) : (
        <>
          <div className="field-grid">
            <label>
              {t('Start date')}{' '}
              <input
                name="start"
                value={start}
                onChange={(e) => setStart(e.target.value)}
                type="date"
                required
                disabled={unavailable}
              />
            </label>
            <label>
              {t('End date')}{' '}
              <input
                name="end"
                value={end}
                onChange={(e) => setEnd(e.target.value)}
                aria-invalid={invalidRange}
                aria-describedby={invalidRange ? 'date-issue' : undefined}
                type="date"
                required
                disabled={unavailable}
              />
            </label>
          </div>
          {invalidRange && (
            <p className="field-error" id="date-issue" role="alert">
              {t(
                days < 1
                  ? 'End date must be on or after start date.'
                  : 'Choose an inclusive date range of up to 31 calendar days',
              )}
            </p>
          )}
          <p className="dataset-period">
            {t('One-minute US regular sessions.')}{' '}
            {source === 'massive-sip'
              ? t('Up to five market sessions.')
              : t('Up to 31 calendar days.')}{' '}
            {!missing && (
              <Link href="/connections">{t('Manage connections')}</Link>
            )}
          </p>
          <details open={days > 1 && !invalidRange}>
            <summary>{t('Corporate actions for multi-date downloads')}</summary>
            <label>
              {t('Actions JSON')}{' '}
              <input
                name="actions"
                type="file"
                accept=".json,application/json"
                disabled={unavailable}
              />
            </label>
            <label className="market-check">
              <input name="no-actions" type="checkbox" disabled={unavailable} />
              {t(
                'I verified there were no corporate actions in this range',
              )}{' '}
            </label>
          </details>
        </>
      )}
      {missing && (
        <p className="source-required" role="status">
          {t(
            !connections.alpaca
              ? 'Connect Alpaca in Connections to access the market calendar'
              : 'Connect Massive in Connections to download SIP history',
          )}{' '}
          <Link href="/connections">{t('Manage connections')} →</Link>
        </p>
      )}
      <button
        className="primary"
        disabled={unavailable || invalidRange || missing}
      >
        {pending ? t('Downloading…') : t('Download and save')}
      </button>
    </form>
  );
}
