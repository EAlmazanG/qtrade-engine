import { useLocale } from './locale';
import { useEffect, useId, useState } from 'react';

const hints: Record<string, string> = {
  threshold:
    'The strategy enters when the close reaches this price and exits below it. Orders use the next eligible open.',
  fast_period: 'Number of closed bars in the shorter moving average.',
  slow_period:
    'Use more bars than the fast period. The strategy waits for the full window.',
  minimum_fills: 'One entry and one exit count as two fills.',
  'Maximum drawdown': 'Largest allowed decline from a previous equity peak.',
  spread_bps: 'Full bid–ask spread. Half applies to each side of a fill.',
  slippage_bps: 'Additional adverse price movement per fill, in basis points.',
  training_bars:
    'Bars used to select parameters before each validation window.',
  test_bars: 'Unseen bars used to score each selected strategy.',
  gap_bars: 'Bars excluded between training and validation to reduce overlap.',
  warmup_bars: 'Earlier bars used to initialize indicators before scoring.',
};
export function Hint({ label, text }: { label: string; text: string }) {
  const { t } = useLocale();
  const id = useId();
  const [anchor, setAnchor] = useState<DOMRect>();
  useEffect(() => {
    if (!anchor) return;
    const dismiss = () => setAnchor(undefined);
    const escape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        dismiss();
      }
    };
    window.addEventListener('keydown', escape);
    window.addEventListener('scroll', dismiss, true);
    window.addEventListener('resize', dismiss);
    return () => {
      window.removeEventListener('keydown', escape);
      window.removeEventListener('scroll', dismiss, true);
      window.removeEventListener('resize', dismiss);
    };
  }, [anchor]);
  return (
    <span
      className="hint"
      onPointerEnter={(event) => {
        if (event.pointerType === 'mouse')
          setAnchor(event.currentTarget.getBoundingClientRect());
      }}
      onPointerLeave={(event) => {
        if (
          event.pointerType === 'mouse' &&
          !event.currentTarget.matches(':focus-within')
        )
          setAnchor(undefined);
      }}
    >
      <button
        type="button"
        aria-label={t('About') + ' ' + t(label)}
        aria-describedby={id}
        aria-expanded={!!anchor}
        onFocus={(event) =>
          setAnchor(event.currentTarget.getBoundingClientRect())
        }
        onClick={(event) =>
          setAnchor(event.currentTarget.getBoundingClientRect())
        }
        onBlur={() => setAnchor(undefined)}
      >
        ?
      </button>
      <span
        id={id}
        role="tooltip"
        hidden={!anchor}
        style={
          anchor
            ? {
                left: Math.max(
                  12,
                  Math.min(anchor.left - 20, window.innerWidth - 292),
                ),
                ...(anchor.top > window.innerHeight / 2
                  ? { bottom: window.innerHeight - anchor.top }
                  : { top: anchor.bottom }),
              }
            : undefined
        }
      >
        {t(text)}
      </span>
    </span>
  );
}

type Props = {
  name: string;
  label: string;
  unit: string;
  value: string;
  change: (value: string) => void;
  error?: string;
  blur?: () => void;
  max?: number;
  min?: number;
};
export function Parameter({
  name,
  label,
  unit,
  value,
  change,
  error,
  blur,
  max,
  min = 0,
}: Props) {
  const { t, language } = useLocale();
  const id = useId();
  const key = name.replace('costs.', '');
  const amount = Number(value);
  const whole = unit === 'bars' || unit === 'whole shares';
  const quantitative = unit.startsWith('bps');
  const step =
    key === 'initial_cash'
      ? 100
      : whole
        ? 1
        : key === 'order_quantity'
          ? 0.001
          : key.includes('per_share')
            ? 0.001
            : 1;
  function adjust(direction: number) {
    const next = amount + direction * step;
    if (Number.isFinite(next))
      change(String(Math.max(min, Number(next.toFixed(10)))));
  }
  return (
    <div className="parameter">
      <div className="param-line">
        <div className="param-label">
          <label htmlFor={id}>{t(label)}</label>
          {hints[key] && <Hint label={label} text={hints[key]} />}
        </div>
        <div className="param-edit">
          {whole && (
            <button
              type="button"
              aria-label={t('Decrease') + ' ' + t(label)}
              onClick={() => adjust(-1)}
              disabled={amount <= min}
            >
              −
            </button>
          )}
          <input
            id={id}
            onBlur={blur}
            aria-label={!unit || max ? t(label) : t(label) + ' ' + t(unit)}
            inputMode={whole ? 'numeric' : 'decimal'}
            value={value}
            onFocus={(event) => event.target.select()}
            required
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? id + '-error' : undefined}
            onKeyDown={(event) => {
              if (['ArrowUp', 'ArrowDown'].includes(event.key)) {
                event.preventDefault();
                adjust(event.key === 'ArrowUp' ? 1 : -1);
              }
            }}
            onChange={(event) => change(event.target.value.replace(',', '.'))}
          />
          <small>
            {unit === 'bars' && amount === 1
              ? t('bar')
              : unit === 'whole shares'
                ? t('shares')
                : unit === 'bps per side'
                  ? t('bps/side')
                  : t(unit)}
          </small>
          {whole && (
            <button
              type="button"
              aria-label={t('Increase') + ' ' + t(label)}
              onClick={() => adjust(1)}
            >
              +
            </button>
          )}
        </div>
      </div>
      {max !== undefined && (
        <input
          className="window-slider"
          type="range"
          min={min}
          max={Math.max(min + 1, max)}
          value={amount}
          aria-label={t(label) + ' ' + t('slider')}
          onChange={(event) => change(event.target.value)}
        />
      )}

      {quantitative && Number.isFinite(amount) && value && (
        <small className="conversion">
          {(amount / 10000).toLocaleString(language, {
            style: 'percent',
            maximumFractionDigits: 8,
          })}
        </small>
      )}
      {key === 'initial_cash' && (
        <div className="quick-values">
          {['1000', '5000', '10000', '25000'].map((preset) => (
            <button
              type="button"
              key={preset}
              aria-pressed={amount === Number(preset)}
              onClick={() => change(preset)}
            >
              {Number(preset) / 1000}k
            </button>
          ))}
        </div>
      )}
      {error && (
        <span className="field-error" id={id + '-error'} role="alert">
          {t(error)}
        </span>
      )}
    </div>
  );
}
