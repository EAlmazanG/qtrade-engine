import { useId, useRef, useState } from 'react';
import { useLocale } from './locale';
import { marketMatch, marketName } from './market-name';

export function SymbolSearch({
  label,
  symbol,
  options,
  change,
  name,
  disabled,
}: {
  label: string;
  symbol: string;
  options: string[];
  change: (value: string) => void;
  name?: string;
  disabled?: boolean;
}) {
  const { t } = useLocale();
  const id = useId();
  const list = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState<string | null>(null);
  const [index, setIndex] = useState(0);
  const open = query !== null;
  const prefix = query?.toUpperCase() ?? '';
  const rank = (value: string) =>
    value === prefix ? 0 : value.startsWith(prefix) ? 1 : 2;
  const matches = (open ? options : [])
    .filter((value) =>
      marketMatch(value, query === symbol && !name ? '' : (query ?? '')),
    )
    .sort((a, b) => rank(a) - rank(b));
  const current = matches[index];
  function choose(value: string) {
    change(value);
    setQuery(null);
    setIndex(0);
  }
  function search(text: string) {
    if (list.current) list.current.scrollTop = 0;
    setQuery(text);
    setIndex(0);
    if (name) change(text);
  }
  return (
    <div className="symbol-search">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        role="combobox"
        name={name}
        required={!!name}
        pattern={name ? '[A-Za-z][A-Za-z0-9.\\-]{0,14}' : undefined}
        disabled={disabled}
        autoComplete="off"
        aria-autocomplete="list"
        aria-expanded={open && matches.length > 0}
        aria-controls={open && matches.length ? id + '-list' : undefined}
        aria-activedescendant={open && current ? id + '-' + index : undefined}
        placeholder={t('Symbol or name')}
        value={query ?? symbol}
        onFocus={(e) => {
          e.target.select();
          setQuery(symbol);
          setIndex(0);
        }}
        onClick={(e) => {
          if (query === null) {
            e.currentTarget.select();
            setQuery(symbol);
            setIndex(0);
          }
        }}
        onBlur={() => setQuery(null)}
        onChange={(e) => search(e.target.value)}
        onKeyDown={(e) => {
          if (e.nativeEvent.isComposing) return;
          if (e.key === 'Escape' && open) {
            e.preventDefault();
            e.stopPropagation();
            setQuery(null);
            return;
          }
          if (e.key === 'Enter' && open) {
            e.preventDefault();
            if (current) choose(current);
            return;
          }
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault();
            if (!open) {
              setQuery('');
              setIndex(0);
              return;
            }
            if (!matches.length) return;
            const next =
              (index + (e.key === 'ArrowDown' ? 1 : -1) + matches.length) %
              matches.length;
            setIndex(next);
            document
              .getElementById(id + '-' + next)
              ?.scrollIntoView?.({ block: 'nearest' });
          }
        }}
      />
      {!open && <small>{marketName(symbol)}</small>}
      {open && !matches.length && (
        <small className="search-empty" role="status">
          {name ? t('Use custom symbol') : t('No matching assets')}
        </small>
      )}
      {open && matches.length > 0 && (
        <div
          ref={list}
          role="listbox"
          id={id + '-list'}
          aria-label={t('Matching assets')}
        >
          {matches.map((value, i) => (
            <div
              key={value}
              role="option"
              aria-selected={value === current}
              id={id + '-' + i}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => choose(value)}
            >
              <strong>{value}</strong>
              <span>{marketName(value)}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
