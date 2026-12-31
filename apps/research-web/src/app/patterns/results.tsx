import { ReplayScope, basisPoints, probability } from './evidence';
import { marketLabel, matchesSearch } from '../market-name';
import { useRef, useState, type CSSProperties } from 'react';
import { useLocale } from '../locale';
import {
  costPercent,
  baseUnit,
  candidate,
  type Row,
  type Report,
} from './contract';
import { useLabel } from './picker';

export function Results({
  data,
  datasetId,
  id,
  reuse,
}: {
  data: Report;
  datasetId: string;
  id: string;
  reuse: (v: string[]) => void;
}) {
  const { t, language } = useLocale(),
    label = useLabel();
  const [filter, setFilter] = useState('');
  const [short, setShort] = useState(false);
  const [selected, setSelected] = useState<Row>();
  const detail = useRef<HTMLElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  function inspect(value: Row, button: HTMLButtonElement) {
    setSelected(value);
    trigger.current = button;
    const target = detail.current;
    if (
      target &&
      target.getBoundingClientRect().top > window.innerHeight - 180
    ) {
      target.focus({ preventScroll: true });
      target.scrollIntoView({ block: 'start' });
    }
  }
  const c = data.config;
  const names = c.combination ?? [];
  const combo = names.length > 0;
  const heading = (r: Row) =>
    !combo
      ? label(r.pattern)
      : r.comparator === 'none'
        ? t('No conditions met')
        : label(r.comparator ?? '', baseUnit(c.source));
  const groups = new Map<string, Row[]>();
  const tests = new Map<string, Row[]>();
  for (const x of data.results) {
    const key = combo ? (x.comparator ?? 'none') : x.pattern;
    const test = x.pattern + ':' + x.horizon;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)?.push(x);
    if (!tests.has(test)) tests.set(test, []);
    tests.get(test)?.push(x);
  }
  const unverified =
    (c.source === 'pattern-minute' || c.source === 'pattern-daily') &&
    !c.calendar_sha256;
  const candidates = unverified ? [] : [...tests.values()].filter(candidate);
  const horizons = [...new Set(data.results.map((row) => row.horizon))].sort(
    (a, b) => a - b,
  );

  const accepted = new Set(candidates.flat());
  const groupsShown = [...groups.values()]
    .map((rows) => (short ? rows.filter((x) => accepted.has(x)) : rows))
    .filter(
      (rows) =>
        rows.length > 0 &&
        matchesSearch(
          heading(rows[0]) + ' ' + (rows[0].comparator ?? rows[0].pattern),
          filter,
        ),
    );
  const scale = Math.max(
    1,
    ...groupsShown.flat().map((x) => Math.abs(x.excess_bps ?? 0)),
  );
  const fmt = (x: number | null) => basisPoints(x, language);
  const signed = (x: number | null) =>
    (x !== null && x > 0 ? '+' : '') + fmt(x);
  const row = selected ?? groupsShown[0]?.[0];
  const comparable = row
    ? (tests.get(row.pattern + ':' + row.horizon) ?? [])
    : [];
  const qualified = !unverified && candidate(comparable);
  return (
    <section>
      <div className="lab-tools">
        <h2>
          {marketLabel(c.instrument)} ·{' '}
          {combo ? t('Combined signal') : t('Scan all patterns')}
        </h2>
        <a
          href={'/api/research/patterns/' + id + '/report'}
          download={'patterns-' + id + '.json'}
        >
          {t('Download JSON')} ↓
        </a>
      </div>
      <ReplayScope source={c.source} />
      {unverified && (
        <p>{t('Unverified calendar. Exploratory results only.')}</p>
      )}
      {combo && (
        <div className="study-conditions">
          {names.map((name, i) => (
            <span key={name}>
              {i > 0 && <b>{t('AND')} </b>}
              {label(name, baseUnit(c.source))}
            </span>
          ))}
        </div>
      )}
      <p>
        {c.source && <strong>{baseUnit(c.source)} · </strong>}
        <code title={datasetId}>{datasetId.slice(0, 8)}</code> ·{' '}
        {c.first.slice(0, 10)} – {c.last.slice(0, 10)} ·{' '}
        {c.bars.toLocaleString(language)} {t('bars')} · {t('Cost')}{' '}
        {costPercent(c.cost_bps, language)} % ·{' '}
        {t(c.research_plan ? 'Attempt limit' : 'Total attempts')} {c.studies} ·{' '}
        {data.family_size.toLocaleString(language)} {t('comparisons')}
      </p>
      {c.clock && names.some((x) => x.includes('@')) && (
        <p>
          {t('Decision close')} ·{' '}
          {c.clock === 'base' ? baseUnit(c.source) : c.clock} ·{' '}
          {t('Horizon unit')} · {baseUnit(c.source)} · {t('Separation')} ·{' '}
          {c.embargo_bars} {t('bars')}
        </p>
      )}
      <div className="pattern-tabs">
        <button
          aria-pressed={!short}
          onClick={() => {
            setShort(false);
            setSelected(undefined);
            setFilter('');
          }}
        >
          {t(combo ? 'All horizons' : 'All results')} · {tests.size}
        </button>
        <button
          aria-pressed={short}
          onClick={() => {
            setShort(true);
            setSelected(undefined);
            setFilter('');
          }}
        >
          {t('Candidates')} · {candidates.length}
        </button>
        <input
          type="search"
          aria-label={t(combo ? 'Find comparison' : 'Find pattern')}
          placeholder={t(combo ? 'Find comparison' : 'Find pattern')}
          value={filter}
          onChange={(e) => {
            setFilter(e.target.value);
            setSelected(undefined);
          }}
        />
      </div>
      <p>
        {short
          ? t(
              'Positive net return and adjusted evidence against every control. Validate in backtests.',
            )
          : combo
            ? t(
                'Each row is a comparison group. Positive values mean the full signal earned more, in bps.',
              )
            : t(
                'Excess vs. control in bps by horizon. Select a value for details.',
              )}
      </p>
      {!data.results.some((x) => x.adjusted_p !== null) && (
        <p role="status">
          {t(
            'Too few matched observations to test any pattern. Try a longer history.',
          )}
        </p>
      )}
      {groupsShown.length > 0 && (
        <p className="lab-key">
          <span className="positive">● {t('positive')}</span>{' '}
          <span className="negative">● {t('negative')}</span>{' '}
          {t(
            'Neutral cells lack adjusted evidence. A dash means no matched pairs.',
          )}
        </p>
      )}
      {!groupsShown.length ? (
        <p>
          {t(
            short && !candidates.length
              ? 'No candidates meet the criteria.'
              : combo
                ? 'No matching comparisons'
                : 'No matching patterns',
          )}
        </p>
      ) : (
        <div className="signal-review">
          <div
            className="signal-grid"
            style={{ '--horizons': horizons.length } as CSSProperties}
          >
            <div className="signal-line signal-head">
              <span>{t(combo ? 'Against' : 'Pattern')}</span>
              {horizons.map((h) => (
                <span key={h}>
                  {h} {t(h === 1 ? 'bar' : 'bars')}
                </span>
              ))}
            </div>
            {groupsShown.map((rows) => (
              <div
                className="signal-line"
                key={rows[0].pattern + rows[0].comparator}
              >
                <button onClick={(e) => inspect(rows[0], e.currentTarget)}>
                  {heading(rows[0])}
                </button>
                {horizons.map((h) => {
                  const x = rows.find((y) => y.horizon === h);
                  return x ? (
                    <button
                      key={h}
                      className={'heat ' + x.status}
                      style={{
                        backgroundImage:
                          'linear-gradient(to right, transparent ' +
                          Math.min(
                            50,
                            50 + (50 * (x.excess_bps ?? 0)) / scale,
                          ) +
                          '%, #71968d 0%, #71968d ' +
                          Math.max(
                            50,
                            50 + (50 * (x.excess_bps ?? 0)) / scale,
                          ) +
                          '%, transparent 0%)',
                        backgroundRepeat: 'no-repeat',
                        backgroundSize: '100% 3px',
                        backgroundPosition: 'bottom',
                      }}
                      aria-pressed={x === row}
                      aria-label={
                        heading(x) +
                        ' · ' +
                        h +
                        ' · ' +
                        signed(x.excess_bps) +
                        ' · ' +
                        t(x.status)
                      }
                      onClick={(e) => inspect(x, e.currentTarget)}
                    >
                      {signed(x.excess_bps)}
                      {['positive', 'negative'].includes(x.status) ? ' ●' : ''}
                    </button>
                  ) : (
                    <span key={h}>—</span>
                  );
                })}
              </div>
            ))}
          </div>
          {row && (
            <aside ref={detail} tabIndex={-1} aria-label={t('Signal details')}>
              {selected && (
                <button
                  className="back-to-signal"
                  onClick={() => {
                    trigger.current?.focus();
                    trigger.current?.scrollIntoView({ block: 'center' });
                  }}
                >
                  ↑ {t('Back to results')}
                </button>
              )}
              <small>
                {t('Horizon')} · {row.horizon}{' '}
                {t(row.horizon === 1 ? 'bar' : 'bars')}
                {c.source && ' · ' + baseUnit(c.source)}
              </small>
              <h3>
                {combo ? t('Comparison group') + ' · ' : ''}
                {heading(row)}
              </h3>
              <strong className={'verdict ' + row.status}>
                {t(row.status)}
              </strong>{' '}
              <span>
                {' '}
                · {row.pairs} {t('matched pairs')}
              </span>
              <p className="study-outcome" aria-live="polite">
                {t(
                  qualified
                    ? 'Candidate for independent validation'
                    : row.status === 'limited'
                      ? 'Even unanimous blocks cannot pass the multiple testing correction.'
                      : row.status === 'insufficient'
                        ? 'Minimum 30 pairs and 12 non-tied blocks.'
                        : combo
                          ? 'The combination does not clear all controls.'
                          : 'No positive net result with adjusted evidence.',
                )}
              </p>
              <dl>
                {[
                  ['Excess (bps)', signed(row.excess_bps)],
                  ['Net (bps)', signed(row.mean_net_bps)],
                  ['Control (bps)', signed(row.control_bps)],
                  [
                    'Net hit rate',
                    row.hit_rate === null ? '—' : fmt(row.hit_rate * 100) + '%',
                  ],
                  ['Adjusted p-value', probability(row.adjusted_p, language)],
                  ['events', row.occurrences],
                  ['censored', row.censored],
                  ...(combo
                    ? [['Eligible controls', row.eligible_controls]]
                    : []),

                  ['positive blocks', row.positive_blocks + '/' + row.blocks],
                  ['Median (bps)', fmt(row.median_net_bps)],
                  [
                    'Favorable / adverse (bps)',
                    fmt(row.favorable_bps) + ' / ' + fmt(row.adverse_bps),
                  ],
                ].map(([key, value]) => (
                  <div key={key}>
                    <dt>{t(String(key))}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
              <button onClick={() => reuse(row.pattern.split('+'))}>
                {t(combo ? 'Refine combination' : 'Combine this pattern')} →
              </button>
              {row.examples?.some((x) => x.matched_closes) && (
                <details>
                  <summary>{t('Matched closes')} · UTC</summary>
                  {row.examples.map((x) => (
                    <section key={x.signal}>
                      <strong>{x.signal.slice(0, 16).replace('T', ' ')}</strong>
                      {Object.entries(x.matched_closes ?? {}).map(([k, v]) => (
                        <small key={k}>
                          {label(k)} · {v.slice(0, 16).replace('T', ' ')}
                        </small>
                      ))}
                    </section>
                  ))}
                </details>
              )}
              <details>
                <summary>{t('Python identifiers')}</summary>
                <code>{row.pattern.split('+').join(', ')}</code>
              </details>
            </aside>
          )}
        </div>
      )}
    </section>
  );
}
