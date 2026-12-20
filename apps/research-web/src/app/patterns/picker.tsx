import { useState } from 'react';
import { useLocale } from '../locale';

export function useLabel() {
  const { t } = useLocale();
  return (id: string) =>
    id
      .split('+')
      .map((x) => t(x.replaceAll('_', ' ')))
      .join(' + ');
}

export function Picker({
  events,
  selection,
  change,
  combine,
  setCombine,
}: {
  combine: boolean;
  setCombine: (x: boolean) => void;
  events: string[];
  selection: string[];
  change: (v: string[]) => void;
}) {
  const { t } = useLocale();
  const label = useLabel();
  const [filter, setFilter] = useState('');

  const [expanded, setExpanded] = useState(false);
  const shown = events.filter((x) =>
    (label(x) + ' ' + x).toLowerCase().includes(filter.toLowerCase()),
  );
  return (
    <section className="lab-picker">
      <div className="pattern-tabs">
        <button
          aria-pressed={!combine}
          onClick={() => {
            setCombine(false);
            change([]);
          }}
        >
          {t('Individual')} · {events.length}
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
        <div className="selected-events">
          {selection.map((x) => (
            <button
              key={x}
              onClick={() => change(selection.filter((y) => y !== x))}
            >
              {label(x)} ×
            </button>
          ))}
          <small>{t('Choose 2–4 events on the same closed bar.')}</small>
        </div>
      )}
      {expanded && (
        <>
          <input
            aria-label={t('Search catalog')}
            placeholder={t('Search catalog')}
            type="search"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
          <div className="lab-catalog">
            {shown.map((x) => (
              <button
                type="button"
                key={x}
                title={x}
                aria-pressed={selection.includes(x)}
                disabled={selection.length >= 4 && !selection.includes(x)}
                onClick={() => {
                  setCombine(true);
                  change(
                    selection.includes(x)
                      ? selection.filter((y) => y !== x)
                      : [...selection, x],
                  );
                }}
              >
                {selection.includes(x) ? '✓ ' : ''}
                {label(x)}
              </button>
            ))}
          </div>
        </>
      )}
      <input type="hidden" name="mode" value={combine ? 'combo' : 'all'} />
    </section>
  );
}
