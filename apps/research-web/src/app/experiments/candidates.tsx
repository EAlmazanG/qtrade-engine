import { useLocale } from '../locale';
import { Hint } from '../parameter';

function pair(
  value: unknown,
): value is { fast_period: number; slow_period: number } {
  return (
    !!value &&
    typeof value === 'object' &&
    'fast_period' in value &&
    'slow_period' in value &&
    typeof value.fast_period === 'number' &&
    typeof value.slow_period === 'number'
  );
}
export function Candidates({
  currency,
  text,
  update,
}: {
  currency: string;
  text: string;
  update: (text: string) => void;
}) {
  const { t } = useLocale();
  let config: unknown;
  try {
    config = JSON.parse(text);
  } catch {
    return null;
  }
  if (!config || typeof config !== 'object') return null;
  const moving = 'period_grid' in config;
  const items: unknown =
    'period_grid' in config
      ? config.period_grid
      : 'thresholds' in config
        ? config.thresholds
        : null;
  if (
    !Array.isArray(items) ||
    !items.every((item) => (moving ? pair(item) : typeof item === 'string'))
  )
    return null;
  const save = (next: unknown[]) =>
    update(
      JSON.stringify(
        { ...config, [moving ? 'period_grid' : 'thresholds']: next },
        null,
        2,
      ),
    );
  return (
    <div className="candidates">
      <div className="param-label">
        {moving
          ? t('Fast / slow periods') + ' (' + t('bars') + ')'
          : t('Closing thresholds') + ' (' + currency + ')'}
        <Hint
          label="candidate values"
          text={
            moving
              ? 'Each pair is one candidate in bars. Keep fast below slow and set warm-up to at least the longest slow period minus one.'
              : 'Each closing price is tested as a separate entry threshold in the dataset currency.'
          }
        />
      </div>
      <div className="candidate-list">
        {items.map((item: unknown, index) => (
          <div className="candidate" key={index}>
            {pair(item) ? (
              (['fast_period', 'slow_period'] as const).map((key) => (
                <input
                  key={key}
                  aria-label={t(key.replace('_', ' ')) + ' ' + (index + 1)}
                  inputMode="numeric"
                  value={item[key]}
                  onFocus={(e) => e.target.select()}
                  onChange={(event) => {
                    const value = Number(event.target.value);
                    if (Number.isSafeInteger(value) && value >= 0)
                      save(
                        items.map((entry, i) =>
                          i === index ? { ...item, [key]: value } : entry,
                        ),
                      );
                  }}
                />
              ))
            ) : (
              <input
                required
                inputMode="decimal"
                aria-label={t('Threshold') + ' ' + (index + 1)}
                value={String(item)}
                onFocus={(e) => e.target.select()}
                onChange={(event) =>
                  save(
                    items.map((entry, i) =>
                      i === index
                        ? event.target.value.replace(',', '.')
                        : entry,
                    ),
                  )
                }
              />
            )}
            <button
              type="button"
              aria-label={t('Remove candidate') + ' ' + (index + 1)}
              disabled={items.length <= 1}
              onClick={() => save(items.filter((_, i) => i !== index))}
            >
              ×
            </button>
          </div>
        ))}
        <button
          type="button"
          className="text-action"
          onClick={() =>
            save([...items, moving ? { fast_period: 1, slow_period: 2 } : ''])
          }
        >
          {t('+ Add')}{' '}
        </button>
      </div>
    </div>
  );
}
