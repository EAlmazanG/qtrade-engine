'use client';
import { useEffect, useState } from 'react';
import { useLocale } from '../locale';
import { type Dataset, datasets, request } from '../research-contract';
import {
  jobs,
  job,
  report,
  catalog,
  type Catalog,
  baseUnit,
  resolution,
  checkSelection,
  settings,
  type Report,
  type Job,
} from './contract';
import { Picker, useLabel } from './picker';
import { Results } from './results';

export default function Patterns() {
  const { t } = useLocale(),
    label = useLabel();
  const [library, setLibrary] = useState<Dataset[]>([]);
  const [events, setEvents] = useState<Catalog>({
    events: [],
    states: [],
    frames: {},
    nativeOnly: [],
  });
  const [asset, setAsset] = useState('');
  const [history, setHistory] = useState<Job[]>([]);
  const [active, setActive] = useState<Job>();
  const [data, setData] = useState<Report>();
  const [selection, change] = useState<string[]>([]);
  const [parent, setParent] = useState<Job>();
  const [editing, setEditing] = useState(true);
  const [error, setError] = useState(false);
  const [sending, setSending] = useState(false);
  const [ready, setReady] = useState(false);
  const [limit, setLimit] = useState(50);
  const [more, setMore] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const busy = active?.status === 'running' || active?.status === 'queued';
  function open(study: Job) {
    setError(false);
    setData(undefined);
    setActive(study);
    window.history.replaceState(null, '', '?study=' + study.id);
    setEditing(false);
    setHistory((old) => [study, ...old.filter((x) => x.id !== study.id)]);
    setExpanded(false);
  }
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      const items: Dataset[] = [];
      let cursor: string | null = null;
      do {
        const page: ReturnType<typeof datasets> = datasets(
          await request(
            'datasets?limit=100' +
              (cursor ? '&after=' + encodeURIComponent(cursor) : ''),
            { signal },
          ),
        );
        items.push(...page.items);
        cursor = page.next_cursor;
      } while (cursor);
      const ids = catalog(await request('patterns/catalog', { signal }));
      const key = new URLSearchParams(window.location.search).get('study');
      if (key && /^[a-f0-9]{64}$/.test(key)) {
        const item = job(await request('patterns/' + key, { signal }));
        if (!signal.aborted) open(item);
      }
      if (!signal.aborted) {
        setEvents(ids);
        setLibrary(items);
        setReady(true);
      }
    }
    void load().catch(() => {
      if (!signal.aborted) setError(true);
    });
    return () => controller.abort();
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const items: Job[] = [];
        let page: Job[] = [];
        for (let offset = 0; offset < limit; offset += 50) {
          page = jobs(
            await request(offset ? 'patterns?offset=' + offset : 'patterns', {
              signal,
            }),
          );
          items.push(...page);
          if (page.length < 50) break;
        }
        if (!signal.aborted) {
          setHistory([...new Map(items.map((x) => [x.id, x])).values()]);
          setMore(page.length === 50);
        }
      } catch {
        if (!signal.aborted) setError(true);
      }
      if (!signal.aborted) timer = setTimeout(refresh, 5000);
    }
    void refresh();
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [limit, active?.status]);
  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    const { signal } = controller;
    const path = 'patterns/' + active.id;
    const timer = setTimeout(
      async () => {
        try {
          if (busy) {
            const next = job(await request(path, { signal }));
            if (!signal.aborted) setActive(next);
          } else if (active.status === 'completed') {
            const result = report(await request(path + '/report', { signal }));
            if (!signal.aborted) setData(result);
          }
        } catch {
          if (!signal.aborted) setError(true);
        }
      },
      busy ? 900 : 0,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [active, busy]);
  async function send(form?: FormData) {
    if (form && combining && (issue || selection.length < 2)) return;
    setSending(true);
    setError(false);
    try {
      const result = form
        ? await request('patterns', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              dataset_id: form.get('asset'),
              cost_bps: form.get('cost'),
              studies: Number(form.get('studies')),
              combination: selection,
              parent_id: parent?.id,
            }),
          })
        : await request('patterns/' + active?.id + '/cancel', {
            method: 'POST',
          });
      open(job(result));
      window.scrollTo(0, 0);
    } catch {
      setError(true);
    } finally {
      setSending(false);
    }
  }
  const [combining, setCombining] = useState(false);
  function edit(names: string[]) {
    window.history.replaceState(null, '', window.location.pathname);
    setParent(
      names.length && active?.status === 'completed' ? active : undefined,
    );
    change(names);
    setCombining(names.length > 0);
    setAsset(active?.dataset_id ?? '');
    setEditing(true);
    setExpanded(false);
    window.scrollTo(0, 0);
  }
  const source = (library.find((x) => x.id === asset) ?? library[0])
    ?.source_format;
  const frames = events.frames[resolution(source)] ?? ['base'];
  const issue = checkSelection(selection, events, frames);
  const previous = active ? settings(active) : undefined;
  const pending = history.filter((s) =>
    ['queued', 'running'].includes(s.status),
  );
  const visible = expanded
    ? history
    : [...pending, ...history.filter((s) => !pending.includes(s)).slice(0, 3)];
  return (
    <main className="research lab">
      <header className="research-header">
        <h1>{t('Patterns')}</h1>
        {!editing && (
          <button className="primary" onClick={() => edit([])}>
            + {t('New study')}
          </button>
        )}
      </header>
      {error && (
        <p role="alert">{t('Unable to load the study. Retry or reload.')}</p>
      )}
      {!ready && !error && <p>{t('Loading…')}</p>}
      {ready && editing && (
        <>
          {parent && (
            <p>
              {t('Based on')}{' '}
              <a href={'?study=' + parent.id}>{parent.id.slice(0, 8)}</a>
            </p>
          )}
          <Picker
            catalog={events}
            frames={frames}
            unit={baseUnit(source)}
            issue={issue}
            selection={selection}
            change={change}
            combine={combining}
            setCombine={setCombining}
          />
          {library.length ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void send(new FormData(e.currentTarget));
              }}
            >
              <label>
                {t('History')}
                <select
                  name="asset"
                  value={
                    library.some((x) => x.id === asset) ? asset : library[0]?.id
                  }
                  onChange={(e) => setAsset(e.target.value)}
                >
                  {library.map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.instrument} · {x.first_opened_at.slice(0, 10)} –{' '}
                      {x.last_closed_at.slice(0, 10)} · {x.candle_count}{' '}
                      {t('bars')} · {x.id.slice(0, 6)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {t('Round trip (bps)')}
                <input
                  type="number"
                  step="0.0001"
                  min="0"
                  max="9999.9999"
                  name="cost"
                  required
                  defaultValue={previous?.cost}
                  placeholder="—"
                />
              </label>
              <label>
                {t('Studies compared')}
                <input
                  type="number"
                  name="studies"
                  required
                  min={parent ? settings(parent).studies + 1 : 1}
                  max="1000000"
                  defaultValue={parent ? settings(parent).studies + 1 : 1}
                />
              </label>
              <button
                className="primary"
                type="submit"
                disabled={
                  sending ||
                  (combining && (Boolean(issue) || selection.length < 2))
                }
              >
                {t('Analyze patterns')}
              </button>
            </form>
          ) : (
            <a href="/assets">{t('Add history')}</a>
          )}
          <p>
            {t(
              'Compare signals with similar periods on the same asset over 1, 5, 10 and 20 bars. Include previous searches in the study count.',
            )}
          </p>
        </>
      )}
      {!editing && busy && (
        <p role="status">
          {t(active.status)} ·{' '}
          {library.find((x) => x.id === active.dataset_id)?.instrument} ·{' '}
          {previous?.names.length
            ? label(previous.names.join('+'))
            : t('Individual')}{' '}
          <button disabled={sending} onClick={() => void send()}>
            {t('Cancel')}
          </button>
        </p>
      )}
      {!editing && active && !busy && active.status !== 'completed' && (
        <p role="status">
          {t(active.status)} ·{' '}
          {library.find((x) => x.id === active.dataset_id)?.instrument} ·{' '}
          {previous?.names.length
            ? label(previous.names.join('+'))
            : t('Individual')}{' '}
          <button onClick={() => edit(previous?.names ?? [])}>
            {t('Review settings')}
          </button>
        </p>
      )}
      {!editing && previous?.parent && (
        <p>
          {t('Based on')}{' '}
          <a href={'?study=' + previous.parent}>
            {previous.parent.slice(0, 8)}
          </a>
        </p>
      )}
      {!editing && active && data && (
        <Results data={data} id={active.id} reuse={edit} />
      )}
      {history.length > 0 && (
        <section className="lab-history">
          <div className="lab-tools">
            <h2>
              {t('Studies')} · {pending.length} {t('active')}
            </h2>
            <button onClick={() => setExpanded(!expanded)}>
              {t(expanded ? 'Show recent' : 'View history')}
            </button>
          </div>
          {visible.map((s) => {
            const config = settings(s);
            return (
              <button
                key={s.id}
                aria-pressed={!editing && active?.id === s.id}
                disabled={sending}
                onClick={() => {
                  open(s);
                  window.scrollTo(0, 0);
                }}
              >
                <strong>
                  {library.find((x) => x.id === s.dataset_id)?.instrument ??
                    s.dataset_id.slice(0, 8)}
                </strong>
                <span>
                  {config.names.length
                    ? label(config.names.join('+'))
                    : t('Individual')}
                  <small>
                    {config.cost} {t('bps')} · {config.studies}{' '}
                    {t('Studies compared')} · {s.id.slice(0, 8)}
                  </small>
                </span>
                <time>{s.created_at.slice(0, 16).replace('T', ' ')} UTC</time>
                <span className={s.status}>{t(s.status)}</span>
              </button>
            );
          })}
          {expanded && more && (
            <button onClick={() => setLimit(limit + 50)}>
              {t('Load more')}
            </button>
          )}
        </section>
      )}
    </main>
  );
}
