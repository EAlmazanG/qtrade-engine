'use client';
import { useEffect, useRef, useState } from 'react';
import { PageTitle, useLocale } from '../locale';
import { marketLabel, matchesSearch } from '../market-name';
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

function Inventory({ kind }: { kind: Kind }) {
  const { t } = useLocale();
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
  function label(r: Rows[number]) {
    return (
      <>
        <strong>{marketLabel(r.instrument)}</strong> ·{' '}
        {kind === 'datasets'
          ? r.description
          : r.date.slice(0, 19).replace('T', ' ') + ' UTC'}
        <small>
          {r.id.slice(0, 10)} · {t(r.status)}
          {kind !== 'datasets' && ' · ' + t('History') + ' ' + r.description}
        </small>
      </>
    );
  }
  return (
    <>
      <div className="storage-bar">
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
        <button
          disabled={busy}
          onClick={() => {
            setNotice('');
            reload();
          }}
        >
          {t('Refresh')}
        </button>
        <button
          className="erase"
          disabled={busy || !chosen.length}
          onClick={() => dialog.current?.showModal()}
        >
          {t('Delete selection')} · {chosen.length}
        </button>
      </div>
      <p role="status">{notice ? t(notice) : !rows ? t('Loading…') : null}</p>
      {rows && (
        <div className="storage-bar">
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
          <small role="status">
            {!rows.length
              ? t('No records yet.')
              : !visible.length
                ? t('No matching records.')
                : visible.length + ' / ' + rows.length}
          </small>
        </div>
      )}
      {!!visible.length && (
        <div className="storage-bar">
          <button
            disabled={!available.length || busy}
            onClick={() =>
              setSelected(
                selected.length
                  ? []
                  : available.slice(0, batchLimit).map((r) => r.id),
              )
            }
          >
            {selected.length
              ? t('Clear selection')
              : available.length > batchLimit
                ? t('Select first available') + ' · ' + batchLimit
                : t('Select available') + ' · ' + available.length}
          </button>
          {available.length > batchLimit && (
            <small>
              {t('Selection limit')} · {batchLimit}
            </small>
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
          <span>{label(r)}</span>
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
          {t('Delete permanently?')} · {chosen.length}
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
            <li key={r.id}>{label(r)}</li>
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
