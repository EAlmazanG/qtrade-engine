'use client';
import { useLocale } from './locale';
import { Metric } from './metric';
import { Bar } from './visual';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { request } from './research-contract';
import { readSummary, runId, type RunSummary } from './compare/run-summary';

export function SavedRuns({
  choose,
}: {
  choose?: (id: string, side: 'left' | 'right') => void;
}) {
  const { t } = useLocale();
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
  }, [cursor]);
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
      <h2>
        {choose ? t('Choose two completed backtests') : t('Saved backtests')}
      </h2>

      {rows.length > 0 && (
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
              {rows.map((row) => (
                <tr key={row.id}>
                  <td>
                    <strong>{row.instrument}</strong>
                    <small>
                      {row.from.slice(0, 10)} – {row.until.slice(0, 10)}
                    </small>
                  </td>
                  <td>
                    {t(row.strategy.replaceAll('-', ' '))}
                    <small>{row.id.slice(0, 8)}</small>
                  </td>
                  <td className={Number(row.netReturn) < 0 ? 'loss' : 'gain'}>
                    {(Number(row.netReturn) * 100).toFixed(2)}%
                    <Bar value={Number(row.netReturn)} limit={scale} />
                  </td>
                  <td>
                    {(Number(row.drawdown) * 100).toFixed(2)}%
                    <Bar loss value={Number(row.drawdown)} limit={scale} />
                  </td>
                  <td>{row.fills}</td>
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
                              t(side)
                            }
                            onClick={() => choose(row.id, side)}
                          >
                            {side === 'left' ? 'A' : 'B'}
                          </button>
                        ))}
                      </>
                    ) : (
                      <Link href={'/?run=' + row.id}>{t('Open →')}</Link>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {message && <p className="dataset-period">{t(message)}</p>}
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
