'use client';

import { marketLabel, equities, pairs } from './market-name';
import { SymbolSearch } from './symbol-search';
import { useLocale } from './locale';
import Link from 'next/link';
import { type FormEvent, useState } from 'react';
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

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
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
            onChange={(event) => setSource(event.target.value)}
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
                defaultValue={period?.[0]}
                type="date"
                required
                disabled={unavailable}
              />
            </label>
            <label>
              {t('End date')}{' '}
              <input
                name="end"
                defaultValue={period?.[1]}
                type="date"
                required
                disabled={unavailable}
              />
            </label>
          </div>
          <p className="dataset-period">
            {t('One-minute US regular sessions.')}{' '}
            {source === 'massive-sip'
              ? t('Up to five market sessions.')
              : t('Up to 31 calendar days.')}{' '}
            <Link href="/connections">{t('Manage connections')}</Link>
          </p>
          <details>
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
      <button disabled={unavailable}>
        {pending ? t('Downloading…') : t('Download and save')}
      </button>
    </form>
  );
}
