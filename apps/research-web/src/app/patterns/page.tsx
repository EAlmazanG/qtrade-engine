'use client';
import { useEffect, useState } from 'react';
import { useLocale } from '../locale';
import { type Dataset, datasets, request } from '../research-contract';
import {
  jobs,
  toBasisPoints,
  costPercent,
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
import { RobustSetup, RobustResults } from './robust-view';
import { draft, prepare } from './robustness';
import { Results } from './results';

export default function Patterns() {
  const { t, language } = useLocale(),
    label = useLabel();
  const [advanced, setAdvanced] = useState(draft());
  const [library, setLibrary] = useState<Dataset[]>([]);
  const [events, setEvents] = useState<Catalog>({
    events: [],
    states: [],
    frames: {},
    nativeOnly: [],
  });
  const [symbolQuery, setSymbolQuery] = useState('');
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
            'datasets?limit=100&include_patterns=true' +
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
        setLibrary(
          items.sort(
            (a, b) =>
              a.instrument.localeCompare(b.instrument) ||
              b.candle_count - a.candle_count,
          ),
        );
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
    if (form && !histories.length) return;
    if (form && (bps === null || !validCount || validation.issue)) return;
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
              cost_bps: bps,
              robustness: advanced.enabled ? validation.options : undefined,
              studies: total,
              combination: combining ? selection : [],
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
  function edit(names: string[], selectedAsset?: string) {
    window.history.replaceState(null, '', window.location.pathname);
    setParent(
      names.length && active?.status === 'completed' ? active : undefined,
    );
    change(names);
    setCombining(names.length > 0);
    setCost(costPercent(previous?.cost ?? '', language));
    setCount(String(names.length && previous ? previous.studies : 0));
    const assetId = selectedAsset ?? active?.dataset_id ?? '';
    const saved = draft(names.length ? previous?.robustness : undefined);
    if (selectedAsset && active && selectedAsset !== active.dataset_id)
      saved.additional = saved.additional.map((x) =>
        x === selectedAsset ? active.dataset_id : x,
      );
    setAdvanced(saved);
    setSymbolQuery('');
    setAsset(assetId);
    setEditing(true);
    setExpanded(false);
    window.scrollTo(0, 0);
  }
  const histories = library.filter((x) =>
    x.instrument.toLowerCase().includes(symbolQuery.trim().toLowerCase()),
  );
  const current =
    histories.find((x) => x.id === asset) ?? histories[0] ?? library[0];
  const source = current?.source_format;
  const frames = events.frames[resolution(source)] ?? ['base'];
  const issue = combining ? checkSelection(selection, events, frames) : '';

  const validation = prepare(
    advanced,
    combining,
    library,
    current,
    frames.length,
  );
  const [cost, setCost] = useState('');
  const [count, setCount] = useState('0');
  const minimum = parent ? settings(parent).studies : 0;
  const total = Number(count) + 1;
  const validCount =
    count !== '' &&
    Number.isInteger(total) &&
    total > minimum &&
    total <= 1000000;
  const bps = toBasisPoints(cost);
  const [query, setQuery] = useState('');
  const unit = baseUnit(source);
  const previous = active ? settings(active) : undefined;
  const pending = history.filter((s) =>
    ['queued', 'running'].includes(s.status),
  );
  const visible = history.filter((s) => {
    const item = library.find((x) => x.id === s.dataset_id);
    const names = settings(s).names;
    return [
      item?.instrument,
      s.id,
      t(s.status),
      names.length ? label(names.join('+')) : t('Scan all patterns'),
    ]
      .join(' ')
      .toLowerCase()
      .includes(query.trim().toLowerCase());
  });
  return (
    <main className="research lab">
      <header className="research-header">
        <h1>{t('Patterns')}</h1>
        <div className="study-nav">
          <button
            aria-pressed={editing && !expanded}
            onClick={() => (editing ? setExpanded(false) : edit([]))}
          >
            {t('New study')}
          </button>
          <button aria-pressed={expanded} onClick={() => setExpanded(true)}>
            {t('Study history')}
            {pending.length > 0 && ' · ' + pending.length + ' ' + t('active')}
          </button>
          {!editing && (
            <button aria-pressed={!expanded} onClick={() => setExpanded(false)}>
              {t('Study details')}
            </button>
          )}
        </div>
      </header>
      {error && (
        <p role="alert">{t('Unable to load the study. Retry or reload.')}</p>
      )}
      {!ready && !error && <p>{t('Loading…')}</p>}
      {ready &&
        editing &&
        (current ? (
          <form
            className="study-builder"
            hidden={expanded}
            onSubmit={(e) => {
              e.preventDefault();
              void send(new FormData(e.currentTarget));
            }}
          >
            <div>
              {parent && (
                <p>
                  {t('Based on')}{' '}
                  <a href={'?study=' + parent.id}>{parent.id.slice(0, 8)}</a>
                </p>
              )}
              <section>
                <h2>
                  <i>01</i>
                  {t('Which market?')}
                </h2>
                {library.length > 8 && (
                  <input
                    type="search"
                    aria-label={t('Find a symbol')}
                    placeholder={t('Find a symbol')}
                    value={symbolQuery}
                    onChange={(e) => {
                      setSymbolQuery(e.target.value);
                      setAdvanced({ ...advanced, additional: [] });
                    }}
                  />
                )}
                {!histories.length && (
                  <p role="alert">{t('No matching symbols')}</p>
                )}
                <select
                  disabled={!histories.length}
                  aria-label={t('History')}
                  name="asset"
                  value={current.id}
                  onChange={(e) => {
                    setAsset(e.target.value);
                    setSymbolQuery('');
                    setAdvanced({ ...advanced, additional: [] });
                  }}
                >
                  {histories.map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.instrument} · {baseUnit(x.source_format)} ·{' '}
                      {x.id.slice(0, 6)} · {x.first_opened_at.slice(0, 10)} –{' '}
                      {x.last_closed_at.slice(0, 10)}
                    </option>
                  ))}
                </select>
                {current.source_format?.startsWith('pattern-') && (
                  <small>
                    {t(
                      'Signal research only. Price returns exclude dividends. Gaps reset the indicators.',
                    )}
                  </small>
                )}
                <small className="mobile-range">
                  {current.first_opened_at.slice(0, 10)} –{' '}
                  {current.last_closed_at.slice(0, 10)}
                </small>
              </section>
              <Picker
                catalog={events}
                frames={frames}
                unit={unit}
                issue={issue}
                selection={selection}
                change={change}
                combine={combining}
                setCombine={setCombining}
              />
              <section>
                <h2>
                  <i>03</i>
                  {t('Costs and prior studies')}
                </h2>
                <div className="study-costs">
                  <div>
                    <label>
                      {t('Total cost per trade (%)')}
                      <input
                        type="text"
                        inputMode="decimal"
                        name="cost"
                        required
                        value={cost}
                        onChange={(e) => setCost(e.target.value)}
                        placeholder={t('e.g. 0.30')}
                        aria-describedby="cost-tip"
                        aria-invalid={Boolean(cost) && bps === null}
                      />
                    </label>
                    <small id="cost-tip">
                      {t('Add fees, spread and slippage for entry and exit.')}
                    </small>
                    {cost && bps === null ? (
                      <small role="alert">
                        {t(
                          'Enter a percentage from 0 to less than 100, with up to 6 decimals.',
                        )}
                      </small>
                    ) : (
                      <strong className="study-equivalent">
                        {bps === null
                          ? t('e.g. 0.30')
                          : costPercent(bps, language)}{' '}
                        % ={' '}
                        {Number(bps ?? 30).toLocaleString(language, {
                          maximumFractionDigits: 4,
                        })}{' '}
                        {t('bps')}
                      </strong>
                    )}
                  </div>
                  <div>
                    <label>
                      {t('Previous attempts at this idea')}
                      <input
                        type="number"
                        name="studies"
                        required
                        min={minimum}
                        max="999999"
                        value={count}
                        onChange={(e) => setCount(e.target.value)}
                        aria-describedby="attempt-tip"
                      />
                    </label>
                    <small id="attempt-tip">
                      {minimum
                        ? t('Minimum from the previous study') + ' · ' + minimum
                        : t(
                            'First time? Leave 0. Count earlier variants, even discarded ones.',
                          )}
                    </small>
                    {validCount && (
                      <strong className="study-equivalent">
                        {t('Total including this study')} · {total}
                      </strong>
                    )}
                    <details className="study-list">
                      <summary>{t('Why count attempts?')}</summary>
                      <p>
                        {t(
                          'One full scan counts as one attempt. Include related tests outside this app. More attempts require stronger evidence to rule out chance.',
                        )}
                      </p>
                    </details>
                  </div>
                </div>
              </section>
              <RobustSetup
                value={advanced}
                change={setAdvanced}
                library={library}
                current={current}
                combo={combining}
                work={validation.work}
                issue={validation.issue}
              />
            </div>
            <aside className="study-preview">
              <strong>{t('Study preview')}</strong>
              <h2>
                {current.instrument} · {unit}
              </h2>
              <small>
                {current.candle_count.toLocaleString()} {t('bars')} ·{' '}
                {t('Cost')}{' '}
                {bps === null ? '—' : costPercent(bps, language) + ' %'}
              </small>
              <hr />
              {!combining ? (
                <p>
                  {events.events.length} {t('patterns tested separately')}
                </p>
              ) : (
                <>
                  <strong>{t('All conditions must hold')}</strong>
                  <ol>
                    {selection.map((k, i) => (
                      <li key={i}>{label(k, unit)}</li>
                    ))}
                  </ol>
                  {selection.length < 2 && (
                    <p>
                      {selection.length === 0
                        ? t('Choose a first event.')
                        : t('Add one more condition.')}
                    </p>
                  )}
                </>
              )}
              <hr />
              <strong>{t('Return after entry')}</strong>
              <div className="study-ruler">
                {(advanced.enabled
                  ? validation.issue
                    ? []
                    : validation.options.horizons
                  : [1, 5, 10, 20]
                ).map((n) => (
                  <span key={n}>{n}</span>
                ))}
              </div>
              <small>
                {t('Bars of')} {unit}
                {advanced.enabled &&
                  ' · ' +
                    t('Robustness') +
                    ' · ' +
                    (advanced.additional.length + 1) +
                    ' × ' +
                    t('Asset')}
              </small>
              <p>
                {t(
                  'Compare net returns with similar periods without the signal.',
                )}
              </p>
              <button
                className="primary"
                type="submit"
                disabled={
                  sending ||
                  !histories.length ||
                  Boolean(validation.issue) ||
                  (cost !== '' && bps === null) ||
                  (combining && (Boolean(issue) || selection.length < 2))
                }
              >
                {t(sending ? 'Sending…' : 'Analyze patterns')}
              </button>
            </aside>
          </form>
        ) : (
          !expanded && <a href="/assets">{t('Add history')}</a>
        ))}
      {!expanded && (
        <>
          {!editing && active?.status === 'completed' && !data && !error && (
            <p role="status">{t('Loading…')}</p>
          )}
          {!editing && busy && (
            <p role="status">
              {t(active.status)} ·{' '}
              {library.find((x) => x.id === active.dataset_id)?.instrument} ·{' '}
              {previous?.names.length
                ? label(previous.names.join('+'))
                : t('Scan all patterns')}{' '}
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
                : t('Scan all patterns')}{' '}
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
          {!editing &&
            active &&
            data &&
            (data.assets && data.config.robustness ? (
              <RobustResults
                report={data}
                assets={data.assets}
                options={data.config.robustness}
                id={active.id}
                reuse={edit}
              />
            ) : (
              <Results data={data} id={active.id} reuse={edit} />
            ))}
        </>
      )}
      {expanded && (
        <section className="lab-history">
          <div className="lab-tools">
            <h2>
              {t('Studies')} · {visible.length}
              {query.trim() && ' / ' + history.length}
            </h2>
            <input
              type="search"
              aria-label={t('Search studies')}
              placeholder={t('Search studies')}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          {!visible.length && <p>{t('No studies to display.')}</p>}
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
                    ? label(
                        config.names.join('+'),
                        baseUnit(
                          library.find((x) => x.id === s.dataset_id)
                            ?.source_format,
                        ),
                      )
                    : t('Scan all patterns')}
                  <small>
                    {config.robustness && t('Robustness') + ' · '}
                    {costPercent(config.cost, language)} % ·{' '}
                    {t('Total attempts')} {config.studies} · {s.id.slice(0, 8)}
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
