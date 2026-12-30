import { SymbolSearch } from './symbol-search';
import { useLocale } from './locale';
import { baseUnit } from './patterns/contract';
import type { Dataset } from './research-contract';

const kinds = {
  stock: 'Stocks',
  etf: 'ETFs',
  index: 'Indices',
  crypto: 'Cryptocurrencies',
};
const frames = ['1m', '1h', '1d'];

function assetType(item: Dataset) {
  return (
    item.asset_type ??
    (item.instrument.startsWith('^')
      ? 'index'
      : item.instrument.includes('/')
        ? 'crypto'
        : 'stock')
  );
}
function frame(item: Dataset) {
  return item.timeframe ?? baseUnit(item.source_format);
}
export function byCoverage(a: Dataset, b: Dataset) {
  return (
    b.candle_count - a.candle_count ||
    b.last_closed_at.localeCompare(a.last_closed_at) ||
    a.id.localeCompare(b.id)
  );
}
export function preferred(items: Dataset[]) {
  return [...items].sort(byCoverage)[0];
}

export function MarketSelector({
  items,
  selected,
  change,
  disabled = false,
}: {
  items: Dataset[];
  selected: Dataset;
  change: (id: string) => void;
  disabled?: boolean;
}) {
  const { t, language } = useLocale();
  const type = assetType(selected);
  const group = items.filter((x) => assetType(x) === type);
  const symbols = [...new Set(group.map((x) => x.instrument))].sort();
  const related = group.filter((x) => x.instrument === selected.instrument);
  const interval = frame(selected);
  const versions = related
    .filter((x) => frame(x) === interval)
    .sort(byCoverage);
  function choose(candidates: Dataset[]) {
    const matching = candidates.filter((x) => frame(x) === interval);
    change(preferred(matching.length ? matching : candidates).id);
  }
  return (
    <fieldset className="market-selector" disabled={disabled}>
      <label>
        {t('Asset type')}
        <select
          value={type}
          onChange={(event) => {
            const subset = items.filter(
              (x) => assetType(x) === event.target.value,
            );
            const first = subset.map((x) => x.instrument).sort()[0];
            choose(subset.filter((x) => x.instrument === first));
          }}
        >
          {Object.entries(kinds)
            .filter(([key]) => items.some((x) => assetType(x) === key))
            .map(([key, name]) => (
              <option key={key} value={key}>
                {t(name)}
              </option>
            ))}
        </select>
      </label>
      <SymbolSearch
        key={type}
        label={t('Stored symbol')}
        symbol={selected.instrument}
        options={symbols}
        change={(value) => choose(group.filter((x) => x.instrument === value))}
      />
      <label>
        {t('Base timeframe')}
        <select
          value={interval}
          onChange={(event) =>
            choose(related.filter((x) => frame(x) === event.target.value))
          }
        >
          {frames
            .filter((key) => related.some((x) => frame(x) === key))
            .map((key) => (
              <option key={key}>{key}</option>
            ))}
        </select>
      </label>
      <div className="market-coverage">
        {versions.length > 1 ? (
          <label className="version-choice">
            <span>
              {t('Version')} · {versions.length}
            </span>
            <select
              aria-label={t('Version')}
              value={selected.id}
              onChange={(event) => change(event.target.value)}
            >
              {versions.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.first_opened_at.slice(0, 10)} –{' '}
                  {x.last_closed_at.slice(0, 10)} ·{' '}
                  {x.candle_count.toLocaleString(language)} {t('bars')} ·{' '}
                  {x.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <>
            <span aria-live="polite">
              {selected.first_opened_at.slice(0, 10)} –{' '}
              {selected.last_closed_at.slice(0, 10)} ·{' '}
              {selected.candle_count.toLocaleString(language)} {t('bars')}
            </span>
            <code>{selected.id.slice(0, 8)}</code>
          </>
        )}
      </div>
    </fieldset>
  );
}
