import { useState } from 'react';
import { useLocale } from '../locale';
import type { Dataset } from '../research-contract';
import { useLabel } from './picker';
import type {
  Draft,
  Finding,
  Asset,
  Options,
  Panel,
  Effect,
} from './robustness';
import { baseUnit, costPercent, resolution, type Report } from './contract';

export function RobustSetup({
  value,
  change,
  library,
  current,
  combo,
  work,
  issue,
}: {
  value: Draft;
  change: (v: Draft) => void;
  library: Dataset[];
  current: Dataset;
  combo: boolean;
  work: number;
  issue: string;
}) {
  const { t, language } = useLocale();
  const patch = (v: Partial<Draft>) => change({ ...value, ...v });
  const block = { minute: 7800, hourly: 720, daily: 252 }[
    resolution(current.source_format)
  ];
  const tooShort = library.filter(
    (x) =>
      (current.id === x.id || value.additional.includes(x.id)) &&
      Math.ceil((x.candle_count - Math.floor(x.candle_count * 0.7)) / block) <
        12,
  );
  const [find, setFind] = useState('');
  const others = library.filter(
    (x) =>
      x.instrument !== current.instrument &&
      x.source_format === current.source_format,
  );
  return (
    <section className="robust-setup">
      <h2>
        <i>04</i>
        {t('Validation')}
      </h2>
      <label className="rb-check">
        <input
          type="checkbox"
          checked={value.enabled}
          onChange={(e) => patch({ enabled: e.target.checked })}
        />
        {t('Run robustness checks')}
      </label>
      <small>
        {t(
          'Discover on the first 70%. Check long and short returns on the last 30% of development data.',
        )}
      </small>
      {value.enabled && (
        <>
          <label>
            {t('Horizons in original bars')}
            <input
              type="text"
              value={value.horizons}
              onChange={(e) => patch({ horizons: e.target.value })}
            />
          </label>
          {!combo && (
            <>
              <label className="rb-check">
                <input
                  type="checkbox"
                  checked={value.all}
                  onChange={(e) => patch({ all: e.target.checked })}
                />
                {t('Scan every available timeframe')}
              </label>
              <label className="rb-check">
                <input
                  type="checkbox"
                  checked={value.auto}
                  onChange={(e) => patch({ auto: e.target.checked })}
                />
                {t('Explore up to 3 pairs per timeframe and horizon')}
              </label>
            </>
          )}
          <div className="study-costs">
            <label>
              {t('Stop loss (%)')}
              <input
                inputMode="decimal"
                value={value.stop}
                onChange={(e) => patch({ stop: e.target.value })}
              />
            </label>
            <label>
              {t('Profit target (%)')}
              <input
                inputMode="decimal"
                value={value.target}
                onChange={(e) => patch({ target: e.target.value })}
              />
            </label>
          </div>
          <small>{t('Exit and cost scenarios are diagnostics only.')}</small>
          <details className="study-list">
            <summary>
              {t('Compare other assets')} · {value.additional.length}/3
            </summary>
            {!others.length && (
              <p>{t('No other histories with this format.')}</p>
            )}
            {others.length > 8 && (
              <input
                type="search"
                aria-label={t('Find a symbol')}
                placeholder={t('Find a symbol')}
                value={find}
                onChange={(e) => setFind(e.target.value)}
              />
            )}
            {others
              .filter(
                (x) =>
                  value.additional.includes(x.id) ||
                  x.instrument.includes(find.trim().toUpperCase()),
              )
              .map((x) => (
                <label key={x.id} className="rb-check">
                  <input
                    type="checkbox"
                    checked={value.additional.includes(x.id)}
                    disabled={
                      !value.additional.includes(x.id) &&
                      (value.additional.length >= 3 ||
                        others.some(
                          (y) =>
                            y.instrument === x.instrument &&
                            value.additional.includes(y.id),
                        ))
                    }
                    onChange={(e) =>
                      patch({
                        additional: e.target.checked
                          ? [...value.additional, x.id]
                          : value.additional.filter((id) => id !== x.id),
                      })
                    }
                  />
                  {x.instrument} · {x.first_opened_at.slice(0, 10)} –{' '}
                  {x.last_closed_at.slice(0, 10)} · {x.id.slice(0, 6)}
                </label>
              ))}
          </details>
          <p>
            {t('Estimated bar visits')} · {work.toLocaleString(language)}
          </p>
          {tooShort.length > 0 && (
            <p className="rb-warning">
              {tooShort.map((x) => x.instrument).join(', ')} ·{' '}
              {t(
                'Validation cannot reach 12 blocks. Results will be descriptive only.',
              )}
            </p>
          )}
          {issue && <p role="alert">{t(issue)}</p>}
        </>
      )}
    </section>
  );
}

type Entry = { asset: Asset; panel: Panel; item: Finding };
const grades = ['stable', 'sensitive', 'unconfirmed', 'insufficient'];
function weakest(items: Effect[]) {
  return items.reduce((a, b) =>
    (b.excess ?? -Infinity) < (a.excess ?? -Infinity) ? b : a,
  );
}
export function RobustResults({
  assets,
  options,
  report,
  id,
  reuse,
}: {
  assets: Asset[];
  options: Options;
  report: Report;
  id: string;
  reuse: (v: string[], asset: string) => void;
}) {
  const { t, language } = useLocale();
  const label = useLabel();
  const [side, setSide] = useState('long');
  const [frame, setFrame] = useState('');
  const [symbol, setSymbol] = useState('');
  const [horizon, setHorizon] = useState('');
  const [query, setQuery] = useState('');
  const [grade, setGrade] = useState('');
  const [chosen, setChosen] = useState<Finding>();
  const [limit, setLimit] = useState(40);
  const unit = baseUnit(report.config.source);
  const fmt = (n: number | null) =>
    n === null ? '—' : n.toLocaleString(language, { maximumFractionDigits: 2 });
  const clock = (s: string) => (s === 'base' ? unit : s);
  const title = (x: Finding) =>
    label(x.pattern, report.config.combination?.length ? unit : undefined);
  const entries: Entry[] = [];
  for (const asset of assets)
    for (const panel of asset.reports)
      for (const item of panel.rows)
        if (
          item.side === side &&
          (!frame || panel.frame === frame) &&
          (!symbol || symbol === asset.id) &&
          (!horizon || Number(horizon) === item.horizon) &&
          (!grade || grade === item.grade) &&
          (!query || title(item).toLowerCase().includes(query.toLowerCase()))
        )
          entries.push({ asset, panel, item });
  entries.sort(
    (a, b) =>
      grades.indexOf(a.item.grade) - grades.indexOf(b.item.grade) ||
      b.item.validation[0].pairs - a.item.validation[0].pairs ||
      a.item.pattern.localeCompare(b.item.pattern),
  );
  const shown = entries.slice(0, limit);
  const current = shown.find((x) => x.item === chosen) ?? shown[0];
  const activePanel = assets.find((a) => a.id === symbol) ?? assets[0];
  const select = (
    name: string,
    value: string,
    set: (v: string) => void,
    items: string[],
    names: string[],
  ) => (
    <label>
      {t(name)}
      <select
        aria-label={t(name)}
        value={value}
        onChange={(e) => {
          set(e.target.value);
          setChosen(undefined);
          setLimit(40);
        }}
      >
        {items.map((v, i) => (
          <option value={v} key={v}>
            {names[i]}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <section className="rb-results">
      <div className="lab-tools">
        <h2>
          {t('Robustness')} · {assets.map((a) => a.instrument).join(' / ')}
        </h2>
        <a href={'/api/research/patterns/' + id + '/report'} download>
          {t('Download JSON')} ↓
        </a>
      </div>
      <p>
        {t('Development split')} 70 / 30 · {t('Cost')}{' '}
        {costPercent(report.config.cost_bps, language)} % ·{' '}
        {t('Correction factor')} × {report.family_size.toLocaleString(language)}
      </p>
      {side === 'short' && (
        <p>
          {t('Short simulation excludes borrowing availability and financing.')}
        </p>
      )}
      <div className="rb-filters">
        {select(
          'Direction',
          side,
          setSide,
          ['long', 'short'],
          [t('Long'), t('Short')],
        )}
        {select(
          'Asset',
          symbol,
          setSymbol,
          ['', ...assets.map((x) => x.id)],
          [t('All'), ...assets.map((x) => x.instrument)],
        )}
        {select(
          'Timeframe',
          frame,
          setFrame,
          ['', ...activePanel.reports.map((p) => p.frame)],
          [t('All'), ...activePanel.reports.map((p) => clock(p.frame))],
        )}
        {select(
          'Horizon',
          horizon,
          setHorizon,
          ['', ...options.horizons.map(String)],
          [t('All'), ...options.horizons.map((n) => n + ' × ' + unit)],
        )}
        {select(
          'Evidence',
          grade,
          setGrade,
          ['', ...grades],
          [t('All'), ...grades.map((g) => t(g))],
        )}
        <input
          aria-label={t('Find pattern')}
          type="search"
          placeholder={t('Find pattern')}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setChosen(undefined);
          }}
        />
      </div>
      <details className="study-list">
        <summary>{t('Search audit and overlapping signals')}</summary>
        {assets.map((a) =>
          a.reports.map((p) => (
            <section key={a.id + p.frame}>
              <strong>
                {a.instrument} · {clock(p.frame)} · {t('Validation from')}{' '}
                {p.split.slice(0, 16).replace('T', ' ')} UTC
              </strong>
              <small>
                {t('Block size')} {p.block} · {t('Separation')} {p.gap}{' '}
                {t('bars')}
              </small>
              {options.auto_pairs &&
                p.searched.map((s) => (
                  <small key={s.horizon}>
                    {s.horizon} × {unit} ·{' '}
                    {s.pairs.map((pair) => label(pair.join('+'))).join(' / ') ||
                      '—'}
                  </small>
                ))}
              {p.overlap.map(([a, b, j]) => (
                <small key={a + b}>
                  {label(a)} ≈ {label(b)} · {fmt(j * 100)} %
                </small>
              ))}
            </section>
          )),
        )}
      </details>
      <p>
        {t(
          'Validation results in bps. Only signals with matched observations in either period are shown.',
        )}{' '}
        · {entries.length}
      </p>
      <div className="rb-layout">
        <div className="rb-list">
          <div>
            <span>{t('Signal')}</span>
            <span>{t('Net (bps)')}</span>
            <span>{t('Excess (bps)')}</span>
            <span>{t('Evidence')}</span>
          </div>
          {shown.map(({ asset, panel, item: x }) => (
            <button
              key={[asset.id, panel.frame, x.pattern, x.horizon].join('/')}
              aria-pressed={x === current?.item}
              onClick={() => setChosen(x)}
            >
              <span>
                {title(x)}
                <small>
                  {asset.instrument} · {clock(panel.frame)} → {x.horizon} ×{' '}
                  {unit}
                </small>
              </span>
              <span>{fmt(x.validation[0].net)}</span>
              <span>{fmt(weakest(x.validation).excess)}</span>
              <span className={'rb-' + x.grade}>{t(x.grade)}</span>
            </button>
          ))}
          {!entries.length && (
            <p>{t('No matches. Check the filters or try a longer history.')}</p>
          )}
          {limit < entries.length && (
            <button className="rb-more" onClick={() => setLimit(limit + 40)}>
              {t('Load more')}
            </button>
          )}
        </div>
        {current && (
          <Evidence
            entry={current}
            entries={assets}
            options={options}
            unit={unit}
            title={title(current.item)}
            reuse={reuse}
            manual={!!report.config.combination?.length}
          />
        )}
      </div>
    </section>
  );
}

function Evidence({
  entry,
  entries,
  options,
  unit,
  title,
  reuse,
  manual,
}: {
  entry: Entry;
  entries: Asset[];

  options: Options;
  unit: string;
  title: string;
  reuse: (v: string[], asset: string) => void;
  manual: boolean;
}) {
  const { t, language } = useLocale();
  const label = useLabel();
  const { item: x, asset, panel } = entry;

  const fmt = (n: number | null) =>
    n === null ? '—' : n.toLocaleString(language, { maximumFractionDigits: 2 });
  const frame = panel.frame === 'base' ? unit : panel.frame;
  return (
    <aside>
      <small>
        {asset.instrument} · {frame} → {x.horizon} × {unit} ·{' '}
        {t(x.side === 'long' ? 'Long' : 'Short')}
      </small>
      <h3>{title}</h3>
      <strong className={'rb-' + x.grade}>{t(x.grade)}</strong>
      <p>
        {t(
          x.grade === 'insufficient'
            ? 'Each period needs 30 pairs and 12 non-tied blocks per comparison.'
            : x.grade === 'stable'
              ? 'Both periods passed. Validation stayed profitable at the highest cost.'
              : x.grade === 'sensitive'
                ? 'Both periods passed, but the highest cost erased the validation gain.'
                : 'Not all comparisons had positive net returns and adjusted evidence in both periods.',
        )}
      </p>
      {x.controls.map((c, i) => (
        <section key={c}>
          <h4>
            {t('Against')}{' '}
            {c === 'none' ? t('No conditions met') : label(c, frame)}
          </h4>
          <dl>
            {[x.discovery[i], x.validation[i]].map((v, j) => (
              <div key={j}>
                <dt>
                  {t(j ? 'Validation' : 'Discovery')} · {v.pairs} {t('Pairs')}
                </dt>
                <dd>
                  {fmt(v.excess)} {t('bps')}
                </dd>
              </div>
            ))}
            <div>
              <dt>{t('positive blocks')}</dt>
              <dd>
                {x.validation[i].wins}/{x.validation[i].blocks}
              </dd>
            </div>
            <div>
              <dt>{t('Adjusted p-value')}</dt>
              <dd>
                {x.validation[i].adjusted?.toLocaleString(language, {
                  maximumSignificantDigits: 3,
                }) ?? '—'}
              </dd>
            </div>
            <div>
              <dt>{t('Block median (bps)')}</dt>
              <dd>{fmt(x.validation[i].median_block)}</dd>
            </div>
            <div>
              <dt>{t('95% interval')}</dt>
              <dd>{x.validation[i].interval?.map(fmt).join(' … ') ?? '—'}</dd>
            </div>
          </dl>
        </section>
      ))}
      <details>
        <summary>{t('Discovery evidence')}</summary>
        <dl>
          {x.discovery.map((v, i) => (
            <div key={x.controls[i]}>
              <dt>
                {i === 0 ? t('No conditions met') : label(x.controls[i], frame)}{' '}
                · {v.wins}/{v.blocks}
              </dt>
              <dd>
                {t('Adjusted p-value')}{' '}
                {v.adjusted?.toLocaleString(language, {
                  maximumSignificantDigits: 3,
                }) ?? '—'}
              </dd>
            </div>
          ))}
        </dl>
      </details>
      <details open>
        <summary>{t('Net by cost (bps)')}</summary>
        <dl>
          {x.cost_scenarios.map(([fee, value]) => (
            <div key={fee}>
              <dt>
                {fmt(fee)} {t('bps')}
              </dt>
              <dd>{fmt(value)}</dd>
            </div>
          ))}
        </dl>
      </details>
      <details>
        <summary>{t('By year and regime')}</summary>
        <dl>
          {[...x.years, ...x.regimes].map(([key, n, value]) => (
            <div key={key}>
              <dt>
                {t(key)} · {n}
              </dt>
              <dd>
                {fmt(value)} {t('bps')}
              </dd>
            </div>
          ))}
        </dl>
      </details>
      <details>
        <summary>{t('Alternative exits')}</summary>
        <p>
          {t('Stop loss (%)')} {options.stop / 100} · {t('Profit target (%)')}{' '}
          {options.target / 100}
        </p>
        <strong>
          {t('Net (bps)')} · {fmt(x.exit_net)}
        </strong>
        <dl>
          {['stop', 'target', 'ambiguous', 'time'].map((k) => (
            <div key={k}>
              <dt>{t('Exit ' + k)}</dt>
              <dd>{x.hits[k] ?? 0}</dd>
            </div>
          ))}
        </dl>
        <small>
          {t('If both levels are touched, the stop takes priority.')}
        </small>
      </details>
      {entries.length > 1 && (
        <details open>
          <summary>{t('Same signal across assets')}</summary>
          <dl>
            {entries.map((a) => {
              const y = a.reports
                .find((p) => p.frame === panel.frame)
                ?.rows.find(
                  (r) =>
                    r.pattern === x.pattern &&
                    r.side === x.side &&
                    r.horizon === x.horizon,
                );
              return (
                <div key={a.id}>
                  <dt>{a.instrument}</dt>
                  <dd>
                    {y ? t(y.grade) + ' · ' + fmt(y.validation[0].net) : '—'}
                  </dd>
                </div>
              );
            })}
          </dl>
        </details>
      )}
      <button
        onClick={() =>
          reuse(
            x.pattern
              .split('+')
              .map((k) =>
                manual || panel.frame === 'base'
                  ? k
                  : k + '@' + panel.frame + ':1:0',
              ),
            asset.id,
          )
        }
      >
        {t('Refine combination')} →
      </button>
    </aside>
  );
}
