import Link from 'next/link';
import { memo } from 'react';
import { Guide } from './visual';
import { useLocale } from './locale';
import type { Dataset } from './research-contract';

export const formatLabels: Record<string, string> = {
  'kraken-ohlcvt': 'Kraken hourly',
  'kraken-ohlc-rest': 'Kraken hourly REST',
  'us-equity-session': 'US equity minute',
  'us-equity-series': 'US equity minute',
  'us-equity-daily': 'US equity daily',
  'lean-daily': 'LEAN daily ZIP + calendar',
};

export const HistoryTable = memo(function HistoryTable({
  catalog,
  datasetId,
  busy,
  message,
  select,
  edit,
}: {
  catalog: Dataset[];
  datasetId: string;
  busy: boolean;
  message: string;
  select: (id: string) => void;
  edit: (row: Dataset) => void;
}) {
  const { t } = useLocale();
  let start = Infinity,
    end = -Infinity,
    mostBars = 1;
  for (const item of catalog) {
    start = Math.min(start, Date.parse(item.first_opened_at));
    end = Math.max(end, Date.parse(item.last_closed_at));
    mostBars = Math.max(mostBars, item.candle_count);
  }
  const span = end - start;
  return (
    <>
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
                  <button type="button" onClick={() => select(item.id)}>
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
                      select(item.id);
                      edit(item);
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
                      title={item.first_opened_at + ' – ' + item.last_closed_at}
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
                  <Link href={'/?dataset=' + item.id}>{t('Backtest →')}</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!catalog.length && !message && (
        <p className="empty">
          {t('No matching histories. Download a market or import a file.')}{' '}
        </p>
      )}
    </>
  );
});
