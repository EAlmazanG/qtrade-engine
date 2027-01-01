import { useLocale } from '../locale';

type Stress = { name: string } & (
  | { multiplier: string }
  | { component: 'spread' | 'slippage'; add_bps: string }
);

export function scenario(value: unknown): value is Stress {
  if (
    !value ||
    typeof value !== 'object' ||
    !('name' in value) ||
    typeof value.name !== 'string'
  )
    return false;
  if ('multiplier' in value)
    return typeof value.multiplier === 'string' && !('component' in value);
  return (
    'component' in value &&
    (value.component === 'spread' || value.component === 'slippage') &&
    'add_bps' in value &&
    typeof value.add_bps === 'string'
  );
}

export function CostScenarios({
  items,
  costs,
  change,
}: {
  items: unknown;
  costs: object;
  change: (items: Stress[]) => void;
}) {
  const { t } = useLocale();
  if (!Array.isArray(items) || !items.every(scenario)) return null;
  const nameFor = (index: number) => {
    let id = index + 1;
    while (items.some((item) => item.name === 'stress_' + id)) id++;
    return 'stress_' + id;
  };
  const zero = Object.values(costs).every((value) => Number(value) === 0);
  const seen = new Set<number>([1]);
  const additions = new Set<number>();
  const duplicate = items.some((item) => {
    const global = 'multiplier' in item;
    const value = global
      ? Number(item.multiplier)
      : Number(item.add_bps) / (item.component === 'spread' ? 2 : 1);
    const group = global ? seen : additions;
    if ((global && zero) || group.has(value)) return true;
    group.add(value);
    return false;
  });
  const update = (index: number, next: Stress) =>
    change(items.map((item, i) => (index === i ? next : item)));
  return (
    <>
      <div className="scenarios">
        <div className="section-heading">
          <strong>{t('Cost stress')}</strong>{' '}
          {items.length < 5 && (
            <button
              type="button"
              onClick={() => {
                let factor = 2;
                while (
                  items.some(
                    (item) =>
                      'multiplier' in item &&
                      Number(item.multiplier) === factor,
                  )
                )
                  factor++;
                change([
                  ...items,
                  { name: nameFor(items.length), multiplier: String(factor) },
                ]);
              }}
            >
              {t('+ Scenario')}
            </button>
          )}
        </div>
        <p>
          {t(
            'Validation repeats for each scenario. ×2 doubles base costs. +5 adds 5 bps to the selected cost.',
          )}
        </p>
        {items.map((item, index) => {
          const global = 'multiplier' in item;
          const name =
            item.name === 'double_costs' ? nameFor(index) : item.name;
          return (
            <span className="scenario" key={index}>
              <select
                aria-label={t('Stress type') + ' ' + (index + 1)}
                value={global ? 'all' : item.component}
                onChange={(event) => {
                  const component = event.target.value;
                  update(
                    index,
                    component === 'spread' || component === 'slippage'
                      ? { name, component, add_bps: '5' }
                      : { name, multiplier: '2' },
                  );
                }}
              >
                <option value="all">{t('All costs')}</option>
                <option value="spread">{t('Spread')}</option>
                <option value="slippage">{t('Slippage per side')}</option>
              </select>
              <span className="scenario-rate">
                {global ? '×' : '+'}
                <input
                  aria-label={
                    t(global ? 'Cost multiplier' : 'Additional bps') +
                    ' ' +
                    (index + 1)
                  }
                  value={global ? item.multiplier : item.add_bps}
                  inputMode="decimal"
                  required
                  onChange={(event) => {
                    const raw = event.target.value.replace(',', '.');
                    update(
                      index,
                      global
                        ? {
                            name: Number(raw) === 2 ? item.name : name,
                            multiplier: raw,
                          }
                        : { ...item, add_bps: raw },
                    );
                  }}
                />
                {!global && t('bps')}
              </span>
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
          );
        })}
      </div>
      {duplicate && (
        <small role="status">
          {t(
            'Some scenarios repeat the same costs. Change the factor or add spread or slippage.',
          )}
        </small>
      )}
    </>
  );
}
