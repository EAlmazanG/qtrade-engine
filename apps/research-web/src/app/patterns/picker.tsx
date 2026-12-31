import { marketLabel, matchesSearch } from '../market-name';
import { useState } from 'react';
import { useLocale } from '../locale';
import { type Catalog, decode, encode } from './contract';

export function useLabel() {
  const { t } = useLocale();
  return (id: string, unit?: string) =>
    id
      .split('+')
      .map((token) => {
        const [symbol, native, condition] = token.split('|');
        const key = condition ?? token;
        const interval = condition ? native : unit;
        const { event, frame, n, lag } = decode(key);
        const name =
          (condition ? marketLabel(symbol) + ' · ' : '') +
          t(event.replaceAll('_', ' '));
        if (!key.includes('@'))
          return interval ? name + ' · ' + interval : name;
        const look = n > 1 ? ' · ' + t('Last') + ' ' + n : '';
        return (
          name +
          ' · ' +
          (frame === 'base' ? (interval ?? t('Native')) : frame) +
          look +
          (lag ? ' · ' + t('Skip') + ' ' + lag : '')
        );
      })
      .join(' + ');
}

type Props = {
  limit: number;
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
  limit,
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
  const list = combine && states ? catalog.states : catalog.events;
  const shown = list.filter((x) => matchesSearch(label(x) + ' ' + x, filter));
  function add(event: string) {
    if (selection.length >= limit) return;
    const options = catalog.nativeOnly.includes(event) ? ['base'] : frames;
    const available = options.find(
      (frame) =>
        !selection.some(
          (key) => decode(key).frame === frame && decode(key).event === event,
        ),
    );
    const frame = available ?? 'base';
    setExpanded(false);
    setFilter('');
    change([
      ...selection,
      encode({ event, frame, n: 1, lag: available ? 0 : 1 }, catalog),
    ]);
  }
  return (
    <section className="lab-picker">
      <h2>2 · {t('What do you want to test?')}</h2>
      <div className="study-modes">
        <button
          type="button"
          aria-pressed={!combine}
          onClick={() => {
            setCombine(false);
            setExpanded(false);
            setStates(false);
            setFilter('');
          }}
        >
          <strong>{t('Scan all patterns')}</strong>
          <small>{t('Measure each pattern independently.')}</small>
        </button>
        <button
          type="button"
          aria-pressed={combine}
          onClick={() => {
            setCombine(true);
            setExpanded(!selection.length);
            setFilter('');
          }}
        >
          <strong>{t('Combine')}</strong>
          <small>
            {t('Test whether 2–4 conditions work better together.')}
          </small>
        </button>
      </div>
      {!combine && (
        <details className="study-list">
          <summary>
            {t('Included patterns')} · {catalog.events.length}
          </summary>
          <input
            type="search"
            aria-label={t('Find in list')}
            placeholder={t('Find in list')}
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') e.preventDefault();
            }}
          />
          {!shown.length && <p role="status">{t('No matching patterns')}</p>}
          <ul>
            {shown.map((x) => (
              <li key={x}>{label(x)}</li>
            ))}
          </ul>
        </details>
      )}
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
                  <small>
                    {i + 1} · {t(state ? 'State' : 'Event')}
                  </small>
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
                <label hidden={state}>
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
                  type="button"
                  aria-label={t('Repeat') + ' ' + label(rule.event)}
                  title={t('Repeat')}
                  disabled={selection.length >= limit}
                  onClick={() => add(rule.event)}
                >
                  {t('Repeat')}
                </button>
                <button
                  type="button"
                  aria-label={t('Remove') + ' ' + label(rule.event)}
                  onClick={() => change(selection.filter((_, j) => i !== j))}
                >
                  {t('Remove')}
                </button>
              </div>
            );
          })}
          {issue && <p role="alert">{t(issue)}</p>}
          {selection.length > 0 && (
            <details className="study-list">
              <summary>{t('How are bars counted?')}</summary>
              <p>
                {t(
                  'A window of 3 with 1 skipped checks the three bars before the latest close. States use one close. Keep a current event on the shortest timeframe.',
                )}
              </p>
            </details>
          )}
          {!expanded && selection.length < limit && (
            <button
              type="button"
              className="add-rule"
              onClick={() => {
                setExpanded(true);
                setStates(false);
              }}
            >
              + {t('Add condition')}
            </button>
          )}
        </>
      )}
      {combine && expanded && (
        <div className="rule-library">
          <div className="pattern-tabs">
            {['Events', 'Trend and context'].map((title, i) => (
              <button
                type="button"
                key={title}
                aria-pressed={states === Boolean(i)}
                onClick={() => {
                  setStates(Boolean(i));
                  setFilter('');
                }}
              >
                {t(title)}
              </button>
            ))}
            <input
              aria-label={t('Search catalog')}
              placeholder={t('Search catalog')}
              type="search"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  if (shown.length === 1) add(shown[0]);
                }
              }}
            />
          </div>
          <p>
            {t(
              states
                ? 'Choose a state that must be true at a close.'
                : 'Choose an event that occurs on a specific bar.',
            )}
          </p>
          {!shown.length && <p>{t('No matching patterns')}</p>}
          <div className="lab-catalog">
            {shown.map((x) => (
              <button
                type="button"
                key={x}
                title={x}
                disabled={selection.length >= limit}
                onClick={() => add(x)}
              >
                <span aria-hidden="true">＋ </span>
                {label(x)}
              </button>
            ))}
          </div>
          {selection.length > 0 && (
            <button type="button" onClick={() => setExpanded(false)}>
              {t('Cancel')}
            </button>
          )}
        </div>
      )}
    </section>
  );
}
