import { marketLabel } from './market-name';
import { useEffect, useRef, useState } from 'react';
import { type Dataset, datasets, request } from './research-contract';
import { useLocale } from './locale';

const day = 86400000;
function bounds(item: Dataset, hourly: boolean) {
  const last = Date.parse(item.last_closed_at);
  return [
    item.first_opened_at.slice(0, hourly ? 16 : 10),
    hourly
      ? item.last_closed_at.slice(0, 16)
      : new Date(last - 1).toISOString().slice(0, 10),
  ];
}
export function resizeHistory(
  item: Dataset,
  source: string,
  start: string,
  end: string,
) {
  const hourly = item.source_format?.startsWith('kraken');
  return request('datasets/' + item.id + '/resize', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({
      source_id: source,
      start: start + (hourly ? ':00Z' : 'T00:00:00Z'),
      stop: hourly
        ? end + ':00Z'
        : new Date(Date.parse(end) + day).toISOString(),
    }),
  });
}
export function HistoryEditor({
  item,
  catalog,
  close,
  save,
  remove,
  acquire,
}: {
  item?: Dataset;
  catalog: Dataset[];
  close: () => void;
  save: (saved: Dataset) => Promise<void>;
  remove: (id: string) => void;
  acquire: (kind: 'file' | 'download', start: string, end: string) => void;
}) {
  const { t } = useLocale();
  const dialog = useRef<HTMLDialogElement>(null);
  const [mode, setMode] = useState<'trim' | 'extend' | 'delete'>('trim');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [removed, setRemoved] = useState<Dataset[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const hourly = !!item?.source_format?.startsWith('kraken');
  const daily = item?.source_format === 'us-equity-daily';
  const [first, last] = item ? bounds(item, hourly) : ['', ''];
  const [start, setStart] = useState(first);
  const [end, setEnd] = useState(last);
  const [source, setSource] = useState(item?.id);
  const options = catalog.filter((other) => {
    if (!item || other.instrument !== item.instrument || item.id === other.id)
      return false;
    const [a, b] = bounds(other, hourly);
    if (hourly) return a <= last && b >= first && (a < first || b > last);
    return (
      (other.source_format === 'us-equity-daily') === daily &&
      a <= first &&
      b >= last &&
      (a < first || b > last)
    );
  });
  const available = options.find((other) => other.id === source);
  const [a, b] = available ? bounds(available, hourly) : [first, last];
  const min = a < first ? a : first,
    max = b > last ? b : last;
  const covered = start >= min && end <= max;
  const valid =
    start &&
    end &&
    (hourly ? start < end : start <= end) &&
    (mode === 'trim'
      ? start >= first && end <= last
      : start <= first && end >= last) &&
    (start !== first || end !== last);
  async function loadRemoved(after = '') {
    try {
      const page = datasets(
        await request(
          'datasets?archived=true' + (after ? '&after=' + after : ''),
        ),
      );
      setRemoved((rows) => (after ? [...rows, ...page.items] : page.items));
      setCursor(page.next_cursor);
    } catch {
      setError('Could not load removed histories.');
    }
  }
  useEffect(() => {
    dialog.current?.showModal();
    if (item) return;
    const controller = new AbortController();
    void request('datasets?archived=true', { signal: controller.signal })
      .then((response) => {
        const page = datasets(response);
        setRemoved(page.items);
        setCursor(page.next_cursor);
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError('Could not load removed histories.');
      });
    return () => controller.abort();
  }, [item]);
  async function apply(
    target: Dataset,
    action: 'resize' | 'delete' | 'restore',
  ) {
    setBusy(true);
    setError('');
    try {
      const path = 'datasets/' + target.id + '/';
      const data =
        action === 'resize'
          ? await resizeHistory(target, source ?? target.id, start, end)
          : await request(path + 'visibility', {
              method: 'POST',
              headers: { 'content-type': 'application/json' },
              body: JSON.stringify({ archived: action === 'delete' }),
            });
      const result = datasets({ items: [data], next_cursor: null }).items[0];
      if (action === 'delete') remove(target.id);
      else await save(result);
      close();
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : 'History update failed.',
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <dialog
      className="config-dialog history-editor"
      ref={dialog}
      onCancel={(e) => {
        if (busy) e.preventDefault();
      }}
      onClose={close}
      aria-label={t(item ? 'Edit history' : 'Removed histories')}
    >
      <div className="section-heading">
        <h2>{item ? marketLabel(item.instrument) : t('Removed histories')}</h2>
        <button disabled={busy} onClick={close}>
          {t('Close ×')}
        </button>
      </div>
      {item ? (
        <>
          <p>
            {first.replace('T', ' ')} – {last.replace('T', ' ')} ·{' '}
            {item.candle_count} {t('bars')} · {item.id.slice(0, 8)}
          </p>
          <nav>
            {(['trim', 'extend', 'delete'] as const).map((key) => (
              <button
                key={key}
                disabled={busy}
                aria-pressed={mode === key}
                onClick={() => {
                  setMode(key);
                  setError('');
                  setSource(item.id);
                  setStart(first);
                  setEnd(last);
                }}
              >
                {t({ trim: 'Trim', extend: 'Extend', delete: 'Remove' }[key])}
              </button>
            ))}
          </nav>
          {mode === 'delete' ? (
            <>
              <p>
                {t(
                  'Remove this version from the library? Saved runs keep their data. You can restore it later.',
                )}
              </p>
              <button
                className="loss"
                disabled={busy}
                onClick={() => void apply(item, 'delete')}
              >
                {t('Confirm removal')}
              </button>
            </>
          ) : (
            <>
              {mode === 'extend' && options.length > 0 && (
                <label>
                  {t('Extend with saved history')}
                  <select
                    value={source}
                    disabled={busy}
                    onChange={(e) => {
                      const chosen = options.find(
                        (row) => row.id === e.target.value,
                      );
                      setSource(e.target.value);
                      const [from, to] = chosen
                        ? bounds(chosen, hourly)
                        : [first, last];
                      setStart(from < first ? from : first);
                      setEnd(to > last ? to : last);
                    }}
                  >
                    <option value={item.id}>{t('New data')}</option>
                    {options.map((row) => (
                      <option key={row.id} value={row.id}>
                        {bounds(row, hourly).join(' – ')} · {row.id.slice(0, 8)}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (valid && covered) void apply(item, 'resize');
                }}
              >
                <div className="field-grid">
                  <label>
                    {t(hourly ? 'Start · UTC' : 'Start date')}
                    <input
                      type={hourly ? 'datetime-local' : 'date'}
                      step={hourly ? 3600 : 1}
                      value={start}
                      min={mode === 'trim' ? first : undefined}
                      max={mode === 'trim' ? last : first}
                      onChange={(e) => setStart(e.target.value)}
                      required
                      disabled={busy}
                    />
                  </label>
                  <label>
                    {t(hourly ? 'End · UTC (exclusive)' : 'End date')}
                    <input
                      type={hourly ? 'datetime-local' : 'date'}
                      step={hourly ? 3600 : 1}
                      value={end}
                      min={mode === 'trim' ? first : last}
                      max={mode === 'trim' ? last : undefined}
                      onChange={(e) => setEnd(e.target.value)}
                      required
                      disabled={busy}
                    />
                  </label>
                </div>
                {mode === 'trim' || available ? (
                  <>
                    <p>{t('Existing versions are preserved.')}</p>
                    <button
                      className="primary"
                      disabled={busy || !valid || !covered}
                    >
                      {t('Save version')}
                    </button>
                  </>
                ) : null}
                {mode === 'extend' && (!available || !covered) && (
                  <>
                    <p>
                      {t(
                        daily
                          ? 'Import a daily archive and calendar covering the full range.'
                          : hourly
                            ? 'Sync recent hours or import a continuous archive. Matching hours are combined automatically.'
                            : 'Download or import the entire extended period.',
                      )}
                    </p>
                    {!daily && (
                      <button
                        type="button"
                        disabled={!valid}
                        onClick={() => acquire('download', start, end)}
                      >
                        {t('Download or sync')} ↗
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={!valid}
                      onClick={() => acquire('file', start, end)}
                    >
                      {t('Import file')} ↗
                    </button>
                  </>
                )}
              </form>
            </>
          )}
        </>
      ) : (
        <>
          {!removed.length && !error && <p>{t('No removed histories.')}</p>}
          {removed.map((row) => (
            <div className="section-heading" key={row.id}>
              <span>
                {marketLabel(row.instrument)} ·{' '}
                {row.first_opened_at.slice(0, 10)} –{' '}
                {row.last_closed_at.slice(0, 10)} · {row.id.slice(0, 8)}
              </span>
              <button
                disabled={busy}
                onClick={() => void apply(row, 'restore')}
              >
                {t('Restore')}
              </button>
            </div>
          ))}
          {cursor && (
            <button disabled={busy} onClick={() => void loadRemoved(cursor)}>
              {t('Load more datasets')}
            </button>
          )}
        </>
      )}
      {error && (
        <p role="alert" className="error">
          {t(error)}
        </p>
      )}
    </dialog>
  );
}
