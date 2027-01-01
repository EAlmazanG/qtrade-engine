'use client';
import { useEffect, useRef, useState } from 'react';
import { PageTitle, useLocale } from '../locale';
import { barInterval, marketLabel, matchesSearch } from '../market-name';
import { formatLabels } from '../history-table';
import { readSummary, type RunSummary } from '../compare/run-summary';
import { request } from '../research-contract';

const batchLimit = 200;
const views = {
  runs: 'Backtesting',
  experiments: 'Experiments',
  patterns: 'Patterns',
  datasets: 'Assets',
};
type Kind = keyof typeof views;
function entries(raw: unknown) {
  if (!Array.isArray(raw)) throw Error();
  return raw.map((item: unknown) => {
    if (!item || typeof item !== 'object') throw Error();
    const { id, revision, instrument, date, status, description, blocked } =
      item as Record<string, unknown>;
    if (
      typeof id !== 'string' ||
      typeof revision !== 'string' ||
      typeof instrument !== 'string' ||
      typeof date !== 'string' ||
      typeof status !== 'string' ||
      typeof description !== 'string' ||
      (blocked !== null && typeof blocked !== 'string')
    )
      throw Error();
    return { id, revision, instrument, date, status, description, blocked };
  });
}
type Rows = ReturnType<typeof entries>;

function RunDetails({ id }: { id: string }) {
  const { t } = useLocale();
  const [item, setItem] = useState<RunSummary>();
  const [failed, setFailed] = useState(false);
  async function inspect() {
    try {
      setFailed(false);
      setItem(readSummary(await request('runs/' + id + '/summary'), id));
    } catch {
      setFailed(true);
    }
  }
  return (
    <details
      onToggle={(e) => {
        if (e.currentTarget.open && !item) void inspect();
      }}
    >
      <summary>{t('Strategy parameters')}</summary>
      {item ? (
        <span>
          {t(item.strategy.replaceAll('-', ' '))} · {item.strategyParameters} ·{' '}
          {t('Order quantity')} {item.quantity} · {barInterval(item.interval)}
        </span>
      ) : (
        t(failed ? 'Could not load records.' : 'Loading…')
      )}
    </details>
  );
}

function Inventory({ kind }: { kind: Kind }) {
  const { t, language } = useLocale();
  const [rows, setRows] = useState<Rows>();
  const [filter, setFilter] = useState('');
  const [selected, setSelected] = useState<string[]>([]);
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const search = useRef<HTMLInputElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const path = 'storage/' + kind;
  useEffect(() => {
    const controller = new AbortController();
    request(path, { signal: controller.signal })
      .then(entries)
      .then((data) => {
        if (!controller.signal.aborted) setRows(data);
      })
      .catch(() => {
        if (!controller.signal.aborted) setNotice('Could not load records.');
      });
    return () => controller.abort();
  }, [path, refresh]);
  function reload() {
    setSelected([]);
    setRows(undefined);
    setRefresh((n) => n + 1);
  }
  const visible = (rows ?? []).filter((r) =>
    matchesSearch(
      [
        marketLabel(r.instrument),
        t(r.status),
        r.date,
        r.description,
        r.id,
        r.blocked ? t(r.blocked) : '',
      ].join(' '),
      filter,
    ),
  );
  const available = visible.filter((x) => !x.blocked);
  const chosen = visible.filter((r) => selected.includes(r.id));
  async function remove() {
    if (!chosen.length || busy) return;
    setBusy(true);
    try {
      const revisions = Object.fromEntries(
        chosen.map((r) => [r.id, r.revision]),
      );
      const result = await request(path + '/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ revisions, confirm: 'delete' }),
      });
      if (
        !result ||
        typeof result !== 'object' ||
        !('deleted' in result) ||
        result.deleted !== chosen.length ||
        !('pending_files' in result)
      )
        throw Error();
      setNotice(
        result.pending_files
          ? 'Records deleted. Some local files could not be removed.'
          : 'Selection deleted.',
      );
    } catch {
      setNotice('Could not confirm deletion. Check the refreshed list.');
    } finally {
      dialog.current?.close();
      search.current?.focus();
      setBusy(false);
      reload();
    }
  }
  function description(value: string) {
    const [format, dates, bars] = value.split(' · ');
    if (!dates || !/^\d+$/.test(bars)) return value;
    return [
      t(formatLabels[format] ?? format),
      dates,
      Number(bars).toLocaleString(language) + ' ' + t('bars'),
    ].join(' · ');
  }
  function label(r: Rows[number]) {
    return (
      <>
        <strong>{marketLabel(r.instrument)}</strong>
        <small>
          {kind === 'datasets'
            ? description(r.description)
            : r.date.slice(0, 19).replace('T', ' ') + ' UTC'}
          {' · '}
          {r.id.slice(0, 10)}
          {kind !== 'datasets' && ' · ' + t('History') + ' ' + r.description}
        </small>
        <span className="storage-status">{t(r.status)}</span>
      </>
    );
  }
  return (
    <>
      <div className="storage-tools">
        <div className="storage-search">
          <svg aria-hidden="true" viewBox="0 0 24 24">
            <circle cx="10" cy="10" r="7" />
            <path d="m15 15 6 6" />
          </svg>
          <input
            ref={search}
            type="search"
            value={filter}
            placeholder={t('Search by symbol, date or ID')}
            aria-label={t('Search by symbol, date or ID')}
            onChange={(e) => {
              setFilter(e.target.value);
              if (rows) setNotice('');
              setSelected([]);
            }}
          />
        </div>
        <button
          disabled={busy || (!rows && !notice)}
          onClick={() => {
            setNotice('');
            reload();
          }}
        >
          <svg aria-hidden="true" viewBox="0 0 24 24">
            <path d="M21 10a9 9 0 0 0-15-5L3 8m0-5v5h5m-5 6a9 9 0 0 0 15 5l3-3m0 5v-5h-5" />
          </svg>
          {t('Refresh')}
        </button>
        <button
          className="erase"
          aria-haspopup="dialog"
          disabled={busy || !chosen.length}
          onClick={() => dialog.current?.showModal()}
        >
          <svg aria-hidden="true" viewBox="0 0 24 24">
            <path d="M3 6h18M9 6V3h6v3m-10 0 1 15h12l1-15M10 10v7m4-7v7" />
          </svg>
          {t('Review deletion')}
          {chosen.length > 0 && <span aria-live="polite">{chosen.length}</span>}
        </button>
      </div>
      {chosen.length > 0 && (
        <small className="reading-note">
          {t('Changing the filter or refreshing clears the selection.')}
        </small>
      )}
      <p role="status">{notice ? t(notice) : !rows ? t('Loading…') : null}</p>
      {rows && (
        <div className="storage-bar inventory-summary">
          <small role="status">
            {!rows.length ? (
              t('No records yet.')
            ) : !visible.length ? (
              t('No matching records.')
            ) : (
              <>
                {visible.length} / {rows.length} ·{' '}
                {visible.length - available.length} {t('protected')} ·{' '}
                {available.length} {t('removable')}
                {selected.length > 0 && available.length > batchLimit && (
                  <>
                    {' '}
                    · {t('Selection limit')} {batchLimit}
                  </>
                )}
              </>
            )}
          </small>
          {filter && (
            <button
              onClick={() => {
                setFilter('');
                setSelected([]);
                setNotice('');
                search.current?.focus();
              }}
            >
              {t('Clear filters')}
            </button>
          )}
          {available.length > 0 && (
            <button
              className="batch-action"
              disabled={busy}
              onClick={() =>
                setSelected(
                  selected.length
                    ? []
                    : available.slice(0, batchLimit).map((r) => r.id),
                )
              }
            >
              {selected.length
                ? t('Deselect all')
                : available.length > batchLimit
                  ? t('Select first available') + ' · ' + batchLimit
                  : t('Select available') + ' · ' + available.length}
            </button>
          )}
        </div>
      )}
      {visible.map((r) => (
        <label key={r.id} className="storage-item">
          <input
            type="checkbox"
            disabled={
              busy ||
              !!r.blocked ||
              (selected.length >= batchLimit && !selected.includes(r.id))
            }
            checked={selected.includes(r.id)}
            onChange={(e) =>
              setSelected(
                e.target.checked
                  ? [...selected, r.id]
                  : selected.filter((id) => id !== r.id),
              )
            }
          />
          <span className="storage-record">{label(r)}</span>
          {r.blocked && <small>{t(r.blocked)}</small>}
        </label>
      ))}
      <dialog
        ref={dialog}
        className="config-dialog storage-modal"
        aria-labelledby="confirm-title"
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
      >
        <h2 id="confirm-title">
          {t('Delete permanently?')} · {t(views[kind])} · {chosen.length}
        </h2>
        <p>
          {t(
            kind === 'datasets'
              ? 'These versions and their local snapshots will be deleted.'
              : 'These jobs, reports and saved cost references will be deleted.',
          )}
        </p>
        <ul>
          {chosen.map((r) => (
            <li key={r.id}>
              <div className="storage-record">{label(r)}</div>
              {kind === 'runs' && r.status === 'completed' && (
                <RunDetails id={r.id} />
              )}
            </li>
          ))}
        </ul>
        <div className="storage-bar">
          <button disabled={busy} onClick={() => dialog.current?.close()}>
            {t('Cancel')}
          </button>
          <button
            className="primary erase"
            disabled={busy}
            onClick={() => void remove()}
          >
            {t('Delete permanently')}
          </button>
        </div>
      </dialog>
    </>
  );
}
export default function Storage() {
  const { t } = useLocale();
  const [kind, setKind] = useState<Kind>('runs');
  return (
    <main className="research storage">
      <header className="research-header">
        <PageTitle name="Storage" />
      </header>
      <div className="pattern-tabs">
        {(Object.keys(views) as Kind[]).map((k) => (
          <button key={k} aria-pressed={kind === k} onClick={() => setKind(k)}>
            {t(views[k])}
          </button>
        ))}
      </div>
      <Inventory key={kind} kind={kind} />
    </main>
  );
}
