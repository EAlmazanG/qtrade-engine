import { useLocale } from '../locale';

type Stress = { name: string; multiplier: string };
function scenario(value: unknown): value is Stress {
  return (
    !!value &&
    typeof value === 'object' &&
    'name' in value &&
    typeof value.name === 'string' &&
    'multiplier' in value &&
    typeof value.multiplier === 'string'
  );
}
export function CostScenarios({
  items,
  change,
}: {
  items: unknown;
  change: (items: Stress[]) => void;
}) {
  const { t } = useLocale();
  if (!Array.isArray(items) || !items.every(scenario)) return null;
  const nameFor = (index: number) => {
    let id = index + 1;
    while (items.some((item) => item.name === 'stress_' + id)) id++;
    return 'stress_' + id;
  };
  return (
    <div className="scenarios">
      <strong>{t('Cost stress')}</strong>
      {items.map((item, index) => (
        <span className="scenario" key={index}>
          <input
            aria-label={t('Cost multiplier') + ' ' + (index + 1)}
            value={item.multiplier}
            inputMode="decimal"
            required
            onChange={(event) => {
              const multiplier = event.target.value.replace(',', '.');
              const name =
                item.name === 'double_costs' && Number(multiplier) !== 2
                  ? nameFor(index)
                  : item.name;
              change(
                items.map((current, i) =>
                  i === index ? { ...current, name, multiplier } : current,
                ),
              );
            }}
          />
          <span>×</span>
          {items.length > 1 && (
            <button
              type="button"
              aria-label={t('Remove scenario') + ' ' + (index + 1)}
              onClick={() => change(items.filter((_, i) => i !== index))}
            >
              −
            </button>
          )}
        </span>
      ))}
      {items.length < 5 && (
        <button
          type="button"
          onClick={() =>
            change([...items, { name: nameFor(items.length), multiplier: '3' }])
          }
        >
          {t('+ Scenario')}
        </button>
      )}
    </div>
  );
}
