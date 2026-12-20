'use client';
import { useEffect, useState } from 'react';
import { useLocale } from '../locale';
import { type Dataset, datasets, request } from '../research-contract';
import { jobs, job, report, type Report, type Row } from './contract';

export default function Patterns() {
  const { t } = useLocale();
  const [library, setLibrary] = useState<Dataset[]>([]);
  const [history, setHistory] = useState<ReturnType<typeof jobs>>([]);
  const [active, setActive] = useState<ReturnType<typeof job>>();
  const [data, setData] = useState<Report>();
  const [error, setError] = useState(false);
  const [sending, setSending] = useState(false);
  const [ready, setReady] = useState(false);
  const busy = active?.status === 'running' || active?.status === 'queued';
  function open(study: ReturnType<typeof job>) {
    setError(false);
    setData(undefined);
    setActive(study);
    setHistory((old) => [study, ...old.filter((x) => x.id !== study.id)]);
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
      const list = jobs(await request('patterns', { signal }));
      if (!signal.aborted) {
        setHistory(list);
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
    if (!active) return;
    const controller = new AbortController();
    const { signal } = controller;
    const path = 'patterns/' + active.id;
    const timer = setTimeout(
      async () => {
        try {
          if (busy) {
            const next = job(await request(path, { signal }));
            if (!signal.aborted) open(next);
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
            }),
          })
        : await request('patterns/' + active?.id + '/cancel', {
            method: 'POST',
          });
      open(job(result));
    } catch {
      setError(true);
    } finally {
      setSending(false);
    }
  }
  return (
    <main className="research lab">
      <header className="research-header">
        <h1>{t('Pattern lab')}</h1>
        {history.length > 0 && (
          <select
            aria-label={t('Recent studies')}
            disabled={sending || busy}
            value={active?.id || ''}
            onChange={(e) => {
              const s = history.find((x) => x.id === e.target.value);
              if (s) open(s);
            }}
          >
            <option disabled value="">
              {t('Recent studies')}
            </option>
            {history.map((s) => (
              <option key={s.id} value={s.id}>
                {library.find((x) => x.id === s.dataset_id)?.instrument} ·{' '}
                {s.created_at.slice(0, 16).replace('T', ' ')} UTC ·{' '}
                {t(s.status)} · {s.id.slice(0, 6)}
              </option>
            ))}
          </select>
        )}
      </header>
      {error && (
        <p role="alert">{t('Unable to load the study. Retry or reload.')}</p>
      )}
      {!ready && !error && <p>{t('Loading…')}</p>}
      {ready &&
        (library.length ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void send(new FormData(e.currentTarget));
            }}
          >
            <label>
              {t('History')}
              <select name="asset">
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
                placeholder="—"
              />
            </label>
            <label>
              {t('Studies compared')}
              <input
                type="number"
                name="studies"
                required
                min="1"
                max="1000000"
                defaultValue="1"
              />
            </label>
            <button
              className="primary"
              type="submit"
              disabled={sending || busy}
            >
              {t('Analyze patterns')}
            </button>
          </form>
        ) : (
          <a href="/assets">{t('Add history')}</a>
        ))}
      {busy && (
        <p role="status">
          {t(active.status)}{' '}
          <button disabled={sending} onClick={() => void send()}>
            {t('Cancel')}
          </button>
        </p>
      )}
      {active && !busy && active.status !== 'completed' && (
        <p role="status">{t(active.status)}</p>
      )}
      {!data && !busy && (
        <p>
          {t(
            'Compare signals with similar periods on the same asset over 1, 5, 10 and 20 bars. Include previous searches in the study count.',
          )}
        </p>
      )}
      {data && active && <Results data={data} id={active.id} />}
    </main>
  );
}

function Results({ data, id }: { data: Report; id: string }) {
  const { t, language } = useLocale();
  const [filter, setFilter] = useState('');
  const [period, setPeriod] = useState('0');
  const [selected, setSelected] = useState<Row>();
  const c = data.config;
  const fmt = (x: number | null) => (x === null ? '—' : x.toFixed(2));
  const name = (row: Row) => t(row.pattern.replaceAll('_', ' '));
  const rows = data.results.filter(
    (x) =>
      (period === '0' || x.horizon === Number(period)) &&
      name(x).toLowerCase().includes(filter.toLowerCase()),
  );
  const scale = Math.max(1, ...rows.map((x) => Math.abs(x.excess_bps ?? 0)));
  const flagged = data.results.filter((x) =>
    ['positive', 'negative'].includes(x.status),
  ).length;
  return (
    <section>
      {!data.results.some((x) => x.adjusted_p !== null) && (
        <p role="status">
          {t(
            'Too few matched observations to test any pattern. Try a longer history.',
          )}
        </p>
      )}
      <div className="lab-tools">
        <h2>
          {c.instrument} · {c.bars} {t('bars')}
        </h2>
        <a
          href={'/api/research/patterns/' + id + '/report'}
          download={'patterns-' + id + '.json'}
        >
          {t('Download JSON')} ↓
        </a>
      </div>
      <p>
        {c.first.slice(0, 10)} – {c.last.slice(0, 10)} · {c.cost_bps} {t('bps')}{' '}
        · {data.family_size} {t('comparisons')} · {flagged}{' '}
        {t('adjusted findings')}
      </p>
      <div className="lab-tools">
        <input
          type="search"
          aria-label={t('Find pattern')}
          placeholder={t('Find pattern')}
          value={filter}
          onChange={(e) => {
            setFilter(e.target.value);
            setSelected(undefined);
          }}
        />
        <select
          aria-label={t('Horizon')}
          value={period}
          onChange={(e) => {
            setPeriod(e.target.value);
            setSelected(undefined);
          }}
        >
          {[0, 1, 5, 10, 20].map((h) => (
            <option key={h} value={h}>
              {h ? h + ' ' + t('bars') : t('All horizons')}
            </option>
          ))}
        </select>
      </div>
      <p>
        {t(
          'Excess is the difference from matched controls. Adjusted p tests consistency across blocks, not future success.',
        )}
      </p>
      {selected && (
        <aside>
          <button
            style={{ float: 'right' }}
            aria-label={t('Close')}
            onClick={() => setSelected(undefined)}
          >
            ×
          </button>
          <strong>
            {name(selected)} · {selected.horizon} {t('bars')}
          </strong>
          <p>
            {selected.occurrences} {t('events')} · {selected.censored}{' '}
            {t('censored')} · {selected.pairs} {t('pairs')} ·{' '}
            {selected.positive_blocks}/{selected.blocks} {t('positive blocks')}
          </p>
          <p>
            {t('Control')} {fmt(selected.control_bps)} · {t('Median')}{' '}
            {fmt(selected.median_net_bps)} · {t('Favorable / adverse')}{' '}
            {fmt(selected.favorable_bps)} / {fmt(selected.adverse_bps)}{' '}
            {t('bps')}
          </p>
        </aside>
      )}
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              {[
                'Pattern',
                'Bars',
                'Pairs',
                'Net hit rate',
                'Net (bps)',
                'Excess (bps)',
                'Adjusted p-value',
                'Evidence',
              ].map((x) => (
                <th key={x}>{t(x)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((x) => (
              <tr
                key={x.pattern + x.horizon}
                onClick={() => setSelected(x)}
                aria-selected={selected === x}
              >
                <td>
                  <button>{name(x)}</button>
                </td>
                <td>{x.horizon}</td>
                <td>{x.pairs}</td>
                <td>
                  {x.hit_rate === null ? '—' : fmt(100 * x.hit_rate) + '%'}
                </td>
                <td>{fmt(x.mean_net_bps)}</td>
                <td>
                  {fmt(x.excess_bps)}
                  <div className="lab-meter">
                    <i
                      style={{
                        width: (Math.abs(x.excess_bps ?? 0) / scale) * 50 + '%',
                        ...((x.excess_bps ?? 0) < 0
                          ? { right: '50%', background: '#b54c35' }
                          : { left: '50%' }),
                      }}
                    />
                  </div>
                </td>
                <td>
                  {x.adjusted_p === null
                    ? '—'
                    : x.adjusted_p.toLocaleString(language, {
                        maximumSignificantDigits: 3,
                      })}
                </td>
                <td>{t(x.status)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!rows.length && <p>{t('No matching patterns')}</p>}
      <small>
        {t(
          'Minimum 30 pairs and 12 non-tied blocks. Negative means weaker than control. Validate separately in backtests.',
        )}
      </small>
    </section>
  );
}
