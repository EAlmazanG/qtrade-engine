import {
  PeriodComparison,
  ReplayScope,
  basisPoints,
  probability,
} from './evidence';
import { marketLabel, matchesSearch } from '../market-name';
import { MarketSelector, preferred } from '../market-selector';
import { useState, useEffect } from 'react';
import { useLocale } from '../locale';
import { finding } from './robustness';
import { request, type Dataset } from '../research-contract';
import { useLabel } from './picker';
import type {
  Draft,
  Finding,
  Signal,
  Asset,
  Options,
  Panel,
  Effect,
} from './robustness';
import { baseUnit, costPercent, type Report } from './contract';

export function RobustSetup({
  linked,
  value,
  change,
  library,
  current,
  combo,
  work,
  issue,
}: {
  linked: boolean;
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
  const [candidate, setCandidate] = useState('');
  const others = library.filter(
    (x) =>
      x.instrument !== current.instrument &&
      x.source_format === current.source_format,
  );
  const chosenAssets = others.filter((x) => value.additional.includes(x.id));
  const available = others.filter(
    (x) => !chosenAssets.some((y) => y.instrument === x.instrument),
  );
  const next =
    available.find((x) => x.id === candidate) ??
    preferred(
      available.filter((x) => x.instrument === available[0]?.instrument),
    );
  return (
    <section className="robust-setup">
      <h2>5 · {t('Validation')}</h2>
      <label className="rb-check">
        <input
          type="checkbox"
          disabled={linked}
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
          {!linked && (
            <details className="study-list">
              <summary>
                {t('Compare other assets')} · {value.additional.length}/3
              </summary>
              {!others.length && (
                <p>{t('No other histories with this format.')}</p>
              )}
              {chosenAssets.map((x) => (
                <div key={x.id} className="asset-tools">
                  <span>
                    {marketLabel(x.instrument)} · {baseUnit(x.source_format)} ·{' '}
                    {x.id.slice(0, 8)}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      patch({
                        additional: value.additional.filter(
                          (id) => id !== x.id,
                        ),
                      })
                    }
                  >
                    {t('Remove')} {x.instrument}
                  </button>
                </div>
              ))}
              {next && value.additional.length < 3 && (
                <>
                  <MarketSelector
                    items={available}
                    selected={next}
                    change={setCandidate}
                  />
                  <button
                    type="button"
                    onClick={() =>
                      patch({ additional: [...value.additional, next.id] })
                    }
                  >
                    {t('Add asset')} · {next.instrument}
                  </button>
                </>
              )}
            </details>
          )}
          <p>
            {t('Estimated bar visits')} · {work.toLocaleString(language)}
          </p>
          {issue && <p role="alert">{t(issue)}</p>}
        </>
      )}
    </section>
  );
}

type Entry = { asset: Asset; panel: Panel; item: Signal };
function evidence(item: Signal) {
  return item.review_ready ? 'For review' : item.grade;
}
const grades = [
  'For review',
  'stable',
  'sensitive',
  'unconfirmed',
  'limited',
  'insufficient',
];
function weakest(items: Pick<Effect, 'excess'>[]) {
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
  const [chosen, setChosen] = useState<Signal>();
  const [limit, setLimit] = useState(40);
  const unit = baseUnit(report.config.source);
  const fmt = (n: number | null) => basisPoints(n, language);
  const clock = (s: string) => (s === 'base' ? unit : s);
  const title = (x: Signal) =>
    label(x.pattern, report.config.combination?.length ? unit : undefined);
  const entries: Entry[] = [];
  const counts = new Map<string, number>();
  for (const asset of assets)
    for (const panel of asset.reports)
      for (const item of panel.rows)
        if (
          item.side === side &&
          (!frame || panel.frame === frame) &&
          (!symbol || symbol === asset.id) &&
          (!horizon || Number(horizon) === item.horizon) &&
          (!query || matchesSearch(title(item) + ' ' + item.pattern, query))
        ) {
          const rating = evidence(item);
          counts.set(rating, (counts.get(rating) ?? 0) + 1);
          if (!grade || grade === rating) entries.push({ asset, panel, item });
        }
  entries.sort(
    (a, b) =>
      grades.indexOf(evidence(a.item)) - grades.indexOf(evidence(b.item)) ||
      b.item.validation[0].pairs - a.item.validation[0].pairs ||
      a.item.pattern.localeCompare(b.item.pattern),
  );
  const shown = entries.slice(0, limit);
  const current = shown.find((x) => x.item === chosen) ?? shown[0];
  const frames = [
    ...new Set(assets.flatMap((a) => a.reports.map((p) => p.frame))),
  ];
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
          {t('Robustness')} ·{' '}
          {assets.map((a) => marketLabel(a.instrument)).join(' / ')}
        </h2>
        <a href={'/api/research/patterns/' + id + '/report'} download>
          {t('Download JSON')} ↓
        </a>
      </div>
      <p>
        {t('Development split')} 70 / 30 · {t('Cost')}{' '}
        {report.config.additional_costs
          ? assets
              .map(
                (asset) =>
                  asset.instrument +
                  ' ' +
                  costPercent(
                    report.config.additional_costs?.[asset.id] ??
                      report.config.cost_bps,
                    language,
                  ) +
                  ' %',
              )
              .join(' · ')
          : costPercent(report.config.cost_bps, language) + ' %'}{' '}
        · {t('Correction factor')} ×{' '}
        {report.family_size.toLocaleString(language)}
      </p>
      {report.config.calendars &&
        Object.values(report.config.calendars).includes(null) && (
          <p>
            {t('Findings using unverified calendars are excluded from review.')}
          </p>
        )}
      <ReplayScope source={report.config.source} short={side === 'short'} />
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
          [t('All'), ...assets.map((x) => marketLabel(x.instrument))],
        )}
        {select(
          'Timeframe',
          frame,
          setFrame,
          ['', ...frames],
          [t('All'), ...frames.map(clock)],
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
          [t('All'), ...grades.map((g) => t(g) + ' · ' + (counts.get(g) ?? 0))],
        )}
        <input
          aria-label={t('Find pattern')}
          type="search"
          placeholder={t('Find pattern')}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setLimit(40);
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
                {marketLabel(a.instrument)} · {clock(p.frame)} ·{' '}
                {t('Validation from')} {p.split.slice(0, 16).replace('T', ' ')}{' '}
                UTC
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
        <strong role="status">
          {t('Results')} · {entries.length.toLocaleString(language)}
        </strong>
        {(query || grade || horizon || symbol || frame) && (
          <button
            className="rb-reset"
            onClick={() => {
              setFrame('');
              setSymbol('');
              setHorizon('');
              setQuery('');
              setGrade('');
              setChosen(undefined);
              setLimit(40);
            }}
          >
            {t('Clear filters')}
          </button>
        )}
        <small>
          {t(
            'Validation in bps. Net uses the baseline control sample. Excess shows the weakest comparison.',
          )}
        </small>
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
                  {marketLabel(asset.instrument)} · {clock(panel.frame)} →{' '}
                  {x.horizon} × {unit}
                </small>
              </span>
              <span>{fmt(x.validation[0].net)}</span>
              <span>{fmt(weakest(x.validation).excess)}</span>
              <span className={'rb-' + x.grade}>{t(evidence(x))}</span>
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
            id={id}
            key={[
              current.asset.id,
              current.panel.frame,
              current.item.side,
              current.item.pattern,
              current.item.horizon,
            ].join('/')}
            family={report.family_size}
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
  id,
  family,
  entry,
  entries,
  options,
  unit,
  title,
  reuse,
  manual,
}: {
  id: string;
  family: number;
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
  const { item, asset, panel } = entry;
  const [detail, setDetail] = useState<Finding>();
  const [failed, setFailed] = useState(false);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (!('detail' in item)) return;
    const controller = new AbortController();
    const { signal } = controller;
    void request('patterns/' + id + '/report?finding=' + item.detail, {
      signal,
    })
      .then((value) => {
        if (
          !finding(value) ||
          value.pattern !== item.pattern ||
          value.side !== item.side ||
          value.horizon !== item.horizon ||
          value.grade !== item.grade ||
          value.review_ready !== item.review_ready
        )
          throw Error('Mismatched study evidence');
        if (!signal.aborted) setDetail(value);
      })
      .catch(() => {
        if (!signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [id, item, attempt]);
  const x = 'detail' in item ? detail : item;
  if (!x)
    return (
      <aside>
        {failed ? (
          <p role="alert">
            {t('Failed to load data')}{' '}
            <button
              onClick={() => {
                setFailed(false);
                retry((n) => n + 1);
              }}
            >
              {t('Retry')}
            </button>
          </p>
        ) : (
          <p role="status">{t('Loading…')}</p>
        )}
      </aside>
    );
  const reference = x.validation[0];

  const fmt = (n: number | null) => basisPoints(n, language);
  const frame = panel.frame === 'base' ? unit : panel.frame;
  return (
    <aside>
      <small>
        {marketLabel(asset.instrument)} · {frame} → {x.horizon} × {unit} ·{' '}
        {t(x.side === 'long' ? 'Long' : 'Short')}
      </small>
      <h3>{title}</h3>
      <strong className={'rb-' + x.grade}>{t(evidence(x))}</strong>
      {x.grouped_adjusted !== undefined &&
        (x.grade === 'stable' || x.grade === 'sensitive') && (
          <p>
            {t('Grouped sign check')} ·{' '}
            <strong>
              {x.grouped_adjusted === null
                ? t('Too few groups')
                : probability(x.grouped_adjusted, language)}
            </strong>
            <br />
            <small>
              {t(
                x.grouped_adjusted === null
                  ? 'A longer sample is needed to check dependence.'
                  : x.grouped_adjusted > 0.05
                    ? 'The effect does not hold across groups of five blocks.'
                    : 'The effect also passes across groups of five blocks.',
              )}
            </small>
          </p>
        )}
      {x.joint_adjusted !== undefined && (
        <>
          <p>
            {t('Adjusted joint p')} ·{' '}
            <strong>{probability(x.joint_adjusted, language)}</strong>
          </p>
          <small>
            {t('The weakest comparison across both periods must pass 0.05.')}
          </small>
          <p>
            {t('Aligned closes')} · {panel.aligned?.join(' / ')}
            <br />
            {t('Joint signals')} · {panel.joint_hits?.join(' / ')}
            <br />
            <small>
              {t('Discovery')} / {t('Validation')}
            </small>
          </p>
        </>
      )}
      <p>
        {t(
          x.grade === 'limited'
            ? 'Even unanimous blocks cannot pass the multiple testing correction.'
            : x.grade === 'insufficient'
              ? 'At least one comparison lacks enough pairs or blocks for the sign test.'
              : x.grade === 'stable'
                ? 'Both periods passed. Validation stayed profitable at the highest cost.'
                : x.grade === 'sensitive'
                  ? 'Both periods passed, but the highest cost erased the validation gain.'
                  : 'Not all comparisons had positive net returns and adjusted evidence in both periods.',
        )}
      </p>
      <p>
        {t('Validation net after costs')} ·{' '}
        <strong>
          {fmt(reference.net)} {t('bps')}
        </strong>
      </p>
      <small>
        {t(
          'Excess compares matched returns. Equal costs cancel. Correlated blocks can overstate evidence.',
        )}
      </small>
      <details className="rb-guide">
        <summary>{t('How to read the checks')}</summary>
        <small>
          {t(
            'Each control needs positive net and excess, a majority of positive blocks and adjusted p ≤ 0.05 in both periods.',
          )}
        </small>
        <small>
          {t(
            'The sign test needs 30 pairs and 12 non-tied blocks. The table shows the minimum blocks needed to pass after correction, even with unanimous signs.',
          )}
        </small>
        <small>
          {t(
            'A dash means unavailable. An exclamation mark flags a missed threshold. 100 bps = 1%.',
          )}
        </small>
      </details>
      {x.controls.map((c, i) => (
        <section key={c}>
          <h4>
            {c === 'none'
              ? t('Baseline · no conditions met')
              : t('Against') + ' ' + label(c, frame)}
          </h4>
          <PeriodComparison
            discovery={x.discovery[i]}
            validation={x.validation[i]}
            family={family}
          />
          <small>{t('Validation')}</small>
          <dl>
            <div>
              <dt>{t('Block median (bps)')}</dt>
              <dd>{fmt(x.validation[i].median_block)}</dd>
            </div>
            <div>
              <dt>{t('Median 95% interval · unadjusted')}</dt>
              <dd>{x.validation[i].interval?.map(fmt).join(' … ') ?? '—'}</dd>
            </div>
            {x.validation[i].grouped && (
              <div>
                <dt>
                  {t('Positive groups of')} {x.validation[i].grouped.width}{' '}
                  {t('blocks')}
                </dt>
                <dd>
                  {x.validation[i].grouped.blocks
                    ? x.validation[i].grouped.wins +
                      '/' +
                      x.validation[i].grouped.blocks
                    : '—'}
                </dd>
              </div>
            )}
          </dl>
        </section>
      ))}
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
                  <dt>{marketLabel(a.instrument)}</dt>
                  <dd>
                    {y
                      ? t(evidence(y)) + ' · ' + fmt(y.validation[0].net)
                      : '—'}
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
