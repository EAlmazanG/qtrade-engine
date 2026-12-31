'use client';
import { barInterval, marketLabel, matchesSearch } from './market-name';
import { exactDecimal, useLocale } from './locale';
import { Metric } from './metric';
import { Bar } from './visual';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { request } from './research-contract';
import { readSummary, runId, type RunSummary } from './compare/run-summary';

export function SavedRuns({
  choose,
  selection,
}: {
  selection?: readonly [string, string];
  choose?: (row: RunSummary, side: 'left' | 'right') => void;
}) {
  const { t, language } = useLocale();
  const percent = new Intl.NumberFormat(language, {
    style: 'percent',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const [filter, setFilter] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [rows, setRows] = useState<RunSummary[]>([]);
  const [cursor, setCursor] = useState('');
  const [next, setNext] = useState('');
  const [message, setMessage] = useState('Loading saved runs…');
  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal };
    async function load() {
      const page = await request(
        'runs/summaries?limit=8' + (cursor ? '&after=' + cursor : ''),
        options,
      );
      if (
        !page ||
        typeof page !== 'object' ||
        !('items' in page) ||
        !Array.isArray(page.items)
      )
        throw new Error();
      if (controller.signal.aborted) return;
      const loaded: RunSummary[] = [];
      for (const row of page.items as unknown[]) {
        if (
          !row ||
          typeof row !== 'object' ||
          !('run_id' in row) ||
          typeof row.run_id !== 'string' ||
          !runId.test(row.run_id)
        )
          continue;
        try {
          loaded.push(readSummary(row, row.run_id));
        } catch {
          continue;
        }
      }
      setRows((previous) => (cursor ? [...previous, ...loaded] : loaded));
      setNext(
        'next_cursor' in page &&
          typeof page.next_cursor === 'string' &&
          runId.test(page.next_cursor)
          ? page.next_cursor
          : '',
      );
      setMessage(
        loaded.length < page.items.length
          ? 'Some reports could not be loaded.'
          : '',
      );
    }
    void load().catch(() => {
      if (!controller.signal.aborted) setMessage('Saved runs unavailable.');
    });
    return () => controller.abort();
  }, [cursor, attempt]);
  const visible = filter.trim()
    ? rows.filter((row) =>
        matchesSearch(
          [
            marketLabel(row.instrument),
            t(row.strategy.replaceAll('-', ' ')),
            row.id,
            barInterval(row.interval),
            row.from.slice(0, 10),
            row.until.slice(0, 10),
          ].join(' '),
          filter,
        ),
      )
    : rows;
  const scale = rows.reduce(
    (max, row) =>
      Math.max(
        max,
        Math.abs(Number(row.netReturn)),
        Math.abs(Number(row.drawdown)),
      ),
    0,
  );
  return (
    <section className="report saved-runs">
      <div className="run-library-heading">
        <h2>
          {choose ? t('Choose two completed backtests') : t('Saved backtests')}
        </h2>
        {rows.length > 0 && (
          <div className="run-search">
            <input
              type="search"
              aria-label={t('Filter loaded backtests')}
              placeholder={t('Symbol, strategy or ID')}
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
            />
            <small aria-live="polite">
              {visible.length} / {rows.length} {t('loaded')}
            </small>
          </div>
        )}
      </div>
      {rows.length > 0 && !visible.length && (
        <p className="empty">{t('No matches in loaded backtests.')}</p>
      )}

      {visible.length > 0 && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{t('Market')}</th>
                <th>{t('Strategy')}</th>
                <th aria-label={t('Net return')}>
                  <Metric name="Net return" />
                </th>
                <th aria-label={t('Drawdown')}>
                  <Metric name="Drawdown" />
                </th>
                <th aria-label={t('Fills')}>
                  <Metric name="Fills" />
                </th>
                <th>{choose ? t('Assign to') : t('Report')}</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((row) => (
                <tr
                  key={row.id}
                  className={
                    selection?.includes(row.id) ? 'selected-row' : undefined
                  }
                >
                  <td>
                    <strong>{marketLabel(row.instrument)}</strong>
                    <small>
                      {row.from.slice(0, 10)} – {row.until.slice(0, 10)}
                    </small>
                  </td>
                  <td>
                    {t(row.strategy.replaceAll('-', ' '))}
                    <small>
                      {row.id.slice(0, 8)} · {barInterval(row.interval)}
                    </small>
                    {choose && (
                      <small className="run-assumptions">
                        {t('Order quantity')}{' '}
                        {exactDecimal(row.quantity, language)} ·{' '}
                        {t('Commission')}{' '}
                        {exactDecimal(t(row.commission), language)}
                      </small>
                    )}
                  </td>
                  <td className={Number(row.netReturn) < 0 ? 'loss' : 'gain'}>
                    <span className="run-caption">{t('Net return')} </span>
                    {percent.format(Number(row.netReturn))}
                    <Bar value={Number(row.netReturn)} limit={scale} />
                  </td>
                  <td>
                    <span className="run-caption">{t('Drawdown')} </span>
                    {percent.format(Number(row.drawdown))}
                    <Bar loss value={Number(row.drawdown)} limit={scale} />
                  </td>
                  <td>
                    {row.fills}
                    <span className="run-caption">
                      {' '}
                      {t(row.fills === 1 ? 'fill' : 'fills')}
                    </span>
                  </td>
                  <td>
                    {choose ? (
                      <>
                        {(['left', 'right'] as const).map((side) => (
                          <button
                            type="button"
                            key={side}
                            aria-label={
                              t('Set') +
                              ' ' +
                              row.instrument +
                              ' ' +
                              row.id.slice(0, 8) +
                              ' ' +
                              t('as') +
                              ' ' +
                              (side === 'left' ? 'A' : 'B')
                            }
                            aria-pressed={
                              selection?.[side === 'left' ? 0 : 1] === row.id
                            }
                            onClick={() => choose(row, side)}
                          >
                            {side === 'left' ? 'A' : 'B'}
                          </button>
                        ))}
                      </>
                    ) : (
                      <Link
                        aria-label={
                          t('Open run') +
                          ' ' +
                          row.instrument +
                          ' ' +
                          row.id.slice(0, 8)
                        }
                        href={'/?run=' + row.id}
                      >
                        {t('Open →')}
                      </Link>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {message && (
        <p className="dataset-period" role="status">
          {t(message)}
          {message === 'Saved runs unavailable.' && (
            <button
              type="button"
              onClick={() => {
                setMessage('Loading…');
                setAttempt((n) => n + 1);
              }}
            >
              {t('Retry')}
            </button>
          )}
        </p>
      )}
      {!message && !rows.length && (
        <p className="empty">{t('Run a backtest to save its results here.')}</p>
      )}
      {next && (
        <button
          onClick={() => {
            setMessage('Loading…');
            setCursor(next);
            setNext('');
          }}
        >
          {t('Load more')}{' '}
        </button>
      )}
    </section>
  );
}
