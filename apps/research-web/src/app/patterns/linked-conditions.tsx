import { marketLabel } from '../market-name';
import { useLocale } from '../locale';
import { MarketSelector, preferred } from '../market-selector';
import type { Dataset } from '../research-contract';
import {
  type Catalog,
  type ContextRule,
  baseUnit,
  decode,
  encode,
  resolution,
} from './contract';
import { useLabel } from './picker';

function series(x: Dataset) {
  return (x.instrument_key ?? x.instrument) + '@' + baseUnit(x.source_format);
}

export function linkOptions(
  library: Dataset[],
  current: Dataset,
  rules: ContextRule[],
) {
  const used = new Set([
    series(current),
    ...library
      .filter((x) => rules.some((r) => r.dataset_id === x.id))
      .map(series),
  ]);
  return library.filter(
    (x) =>
      !used.has(series(x)) &&
      x.first_opened_at < current.last_closed_at &&
      x.last_closed_at > current.first_opened_at,
  );
}

export function contextName(rule: ContextRule, library: Dataset[]) {
  const item = library.find((x) => x.id === rule.dataset_id);
  return [
    item?.instrument ?? rule.dataset_id.slice(0, 8),
    item ? baseUnit(item.source_format) : '?',
    rule.condition,
  ].join('|');
}

export function LinkedConditions({
  library,
  current,
  rules,
  change,
  catalog,
  slots,
}: {
  library: Dataset[];
  current: Dataset;
  rules: ContextRule[];
  change: (rules: ContextRule[]) => void;
  catalog: Catalog;
  slots: number;
}) {
  const { t } = useLocale();
  const label = useLabel();
  const available = linkOptions(library, current, rules);
  const next =
    preferred(available.filter((x) => x.instrument === current.instrument)) ??
    preferred(available);
  function initial(dataset: Dataset): ContextRule {
    return {
      dataset_id: dataset.id,
      condition: catalog.states.includes('trend_up')
        ? 'trend_up@base:1:0'
        : catalog.events[0],
      max_age_minutes: 0,
    };
  }
  if (!slots && !rules.length) return null;
  return (
    <div className="linked-rules">
      {rules.length > 0 && (
        <small>
          {t(
            'Only closed bars qualify. Each context close is used once. Zero minutes requires simultaneous closes.',
          )}
        </small>
      )}
      {rules.map((rule, i) => {
        const item = library.find((x) => x.id === rule.dataset_id);
        const remove = (
          <button
            type="button"
            onClick={() => change(rules.filter((_, j) => j !== i))}
          >
            {t('Remove context')}
          </button>
        );
        if (!item)
          return (
            <div key={i}>
              {t('Missing history')} {remove}
            </div>
          );
        const options = linkOptions(
          library,
          current,
          rules.filter((_, j) => i !== j),
        );
        const spec = decode(rule.condition);
        const unit = baseUnit(item.source_format);
        const clocks = catalog.nativeOnly.includes(spec.event)
          ? ['base']
          : (catalog.frames[resolution(item.source_format)] ?? ['base']);
        function update(patch: Partial<ContextRule>) {
          change(rules.map((r, j) => (i === j ? { ...r, ...patch } : r)));
        }
        function setCondition(patch: Partial<typeof spec>) {
          update({ condition: encode({ ...spec, ...patch }, catalog) });
        }
        return (
          <div className="linked-rule" key={i}>
            <div className="section-heading">
              <strong>
                {t('Context')} {i + 1} · {marketLabel(item.instrument)}
              </strong>
              {remove}
            </div>
            <MarketSelector
              items={options}
              selected={item}
              change={(id) => {
                const selected = options.find((x) => x.id === id)!;
                const compatible = unit === baseUnit(selected.source_format);
                update(compatible ? { dataset_id: id } : initial(selected));
              }}
            />
            <div className="linked-fields">
              <label>
                {t('Context signal')}
                <select
                  value={spec.event}
                  onChange={(e) =>
                    setCondition({
                      event: e.target.value,
                      n: 1,
                      lag: 0,
                      frame: catalog.nativeOnly.includes(e.target.value)
                        ? 'base'
                        : spec.frame,
                    })
                  }
                >
                  {[catalog.states, catalog.events].map((events, j) => (
                    <optgroup
                      key={j}
                      label={t(j ? 'Events' : 'Trend and context')}
                    >
                      {events
                        .filter(
                          (x) =>
                            unit === '1m' || !catalog.nativeOnly.includes(x),
                        )
                        .map((x) => (
                          <option value={x} key={x}>
                            {label(x)}
                          </option>
                        ))}
                    </optgroup>
                  ))}
                </select>
              </label>
              <label>
                {t('Signal timeframe')}
                <select
                  value={spec.frame}
                  onChange={(e) => setCondition({ frame: e.target.value })}
                >
                  {clocks.map((f) => (
                    <option key={f} value={f}>
                      {f === 'base' ? unit : f}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {t('Maximum age (min)')}
                <input
                  type="number"
                  min={0}
                  max={10080}
                  required
                  value={
                    Number.isNaN(rule.max_age_minutes)
                      ? ''
                      : rule.max_age_minutes
                  }
                  onChange={(e) =>
                    update({ max_age_minutes: e.target.valueAsNumber })
                  }
                />
              </label>
              {!catalog.states.includes(spec.event) && (
                <label>
                  {t('Window')}
                  <select
                    value={spec.n}
                    onChange={(e) =>
                      setCondition({ n: Number(e.target.value) })
                    }
                  >
                    {Array.from({ length: 50 }, (_, j) => (
                      <option key={j}>{j + 1}</option>
                    ))}
                  </select>
                </label>
              )}
              <label>
                {t('Skip recent bars')}
                <select
                  value={spec.lag}
                  onChange={(e) =>
                    setCondition({ lag: Number(e.target.value) })
                  }
                >
                  {Array.from({ length: 51 }, (_, j) => (
                    <option key={j}>{j}</option>
                  ))}
                </select>
              </label>
            </div>
          </div>
        );
      })}
      {rules.length < slots &&
        (next ? (
          <button
            type="button"
            onClick={() => change([...rules, initial(next)])}
          >
            + {t('Add another asset or timeframe')}
          </button>
        ) : (
          <small>{t('No other overlapping histories.')}</small>
        ))}
    </div>
  );
}
