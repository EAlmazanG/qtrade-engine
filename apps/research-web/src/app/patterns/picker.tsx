import { useState } from 'react';
import { useLocale } from '../locale';
import { type Catalog, decode, encode } from './contract';

export function useLabel() {
  const { t } = useLocale();
  return (id: string) =>
    id
      .split('+')
      .map((key) => {
        const { event, frame, n, lag } = decode(key);
        const name = t(event.replaceAll('_', ' '));
        if (!key.includes('@')) return name;
        const look = n > 1 ? ' · ' + t('Last') + ' ' + n : '';
        return (
          name +
          ' · ' +
          (frame === 'base' ? t('Native') : frame) +
          look +
          (lag ? ' · −' + lag : '')
        );
      })
      .join(' + ');
}

type Props = {
  catalog: Catalog;
  frames: string[];
  unit: string;
  issue: string;
  selection: string[];
  change: (v: string[]) => void;
  combine: boolean;
  setCombine: (v: boolean) => void;
};
export function Picker({
  catalog,
  frames,
  unit,
  issue,
  selection,
  change,
  combine,
  setCombine,
}: Props) {
  const { t } = useLocale();
  const label = useLabel();
  const [filter, setFilter] = useState('');
  const [expanded, setExpanded] = useState(false);
  const [states, setStates] = useState(false);
  const list = states ? catalog.states : catalog.events;
  const shown = list.filter((x) =>
    (label(x) + ' ' + x).toLowerCase().includes(filter.toLowerCase()),
  );
  function add(event: string) {
    const options = catalog.nativeOnly.includes(event) ? ['base'] : frames;
    const available = options.find(
      (frame) =>
        !selection.some(
          (key) => decode(key).frame === frame && decode(key).event === event,
        ),
    );
    const frame = available ?? 'base';
    setCombine(true);
    change([
      ...selection,
      encode({ event, frame, n: 1, lag: available ? 0 : 1 }, catalog),
    ]);
  }
  return (
    <section className="lab-picker">
      <div className="pattern-tabs">
        <button
          aria-pressed={!combine}
          onClick={() => {
            setCombine(false);
            change([]);
            setStates(false);
          }}
        >
          {t('Individual')} · {catalog.events.length}
        </button>
        <button
          aria-pressed={combine}
          onClick={() => {
            setCombine(true);
            setExpanded(true);
          }}
        >
          {t('Combine')}
        </button>
        <button onClick={() => setExpanded(!expanded)} aria-expanded={expanded}>
          {t('Catalog')} {expanded ? '−' : '+'}
        </button>
      </div>
      {combine && (
        <>
          {selection.map((key, i) => {
            const rule = decode(key);
            const state = catalog.states.includes(rule.event);
            const options = catalog.nativeOnly.includes(rule.event)
              ? ['base']
              : frames;
            function update(values: Partial<typeof rule>) {
              change(
                selection.map((k, j) =>
                  i === j ? encode({ ...rule, ...values }, catalog) : k,
                ),
              );
            }
            return (
              <div className="context-row" key={i}>
                <div>
                  <small>{t(state ? 'State' : 'Event')}</small>
                  <strong>{label(rule.event)}</strong>
                </div>
                <label>
                  {t('Timeframe')}
                  <select
                    value={rule.frame}
                    onChange={(e) => update({ frame: e.target.value })}
                  >
                    {!options.includes(rule.frame) && (
                      <option disabled value={rule.frame}>
                        {rule.frame}
                      </option>
                    )}
                    {options.map((frame) => (
                      <option key={frame} value={frame}>
                        {frame === 'base' ? unit : frame}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  {t('Window')}
                  <select
                    disabled={state}
                    value={rule.n}
                    onChange={(e) => update({ n: Number(e.target.value) })}
                  >
                    {Array.from({ length: 50 }, (_, j) => (
                      <option key={j} value={j + 1}>
                        {j === 0 ? t('Last close') : t('Last') + ' ' + (j + 1)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  {t('Skip recent bars')}
                  <select
                    value={rule.lag}
                    onChange={(e) => update({ lag: Number(e.target.value) })}
                  >
                    {Array.from({ length: 51 }, (_, j) => (
                      <option key={j} value={j}>
                        {j}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  aria-label={t('Repeat') + ' ' + label(rule.event)}
                  title={t('Repeat')}
                  disabled={selection.length >= 4}
                  onClick={() => add(rule.event)}
                >
                  ＋
                </button>
                <button
                  aria-label={t('Remove') + ' ' + label(rule.event)}
                  onClick={() => change(selection.filter((_, j) => i !== j))}
                >
                  ×
                </button>
              </div>
            );
          })}
          {issue ? (
            <p role="alert">{t(issue)}</p>
          ) : (
            <p>
              {t(
                'Combine 2–4 conditions. Count only closed bars in each timeframe.',
              )}
            </p>
          )}
        </>
      )}
      {expanded && (
        <>
          <div className="pattern-tabs">
            <button
              aria-pressed={!states}
              onClick={() => {
                setStates(false);
                setFilter('');
              }}
            >
              {t('Events')}
            </button>
            <button
              aria-pressed={states}
              onClick={() => {
                setStates(true);
                setFilter('');
              }}
            >
              {t('Trend and context')}
            </button>
            <input
              aria-label={t('Search catalog')}
              placeholder={t('Search catalog')}
              type="search"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            />
          </div>
          <div className="lab-catalog">
            {shown.map((x) => (
              <button
                type="button"
                key={x}
                title={x}
                aria-pressed={selection.some((k) => decode(k).event === x)}
                disabled={selection.length >= 4}
                onClick={() => add(x)}
              >
                {selection.some((k) => decode(k).event === x) ? '＋ ' : ''}
                {label(x)}
              </button>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
