import { useState } from 'react';
import { useLocale } from '../locale';
import { Parameter } from '../parameter';

type Values = Record<string, unknown>;

function percentage(value: string, reverse = false) {
  if (!/^\d+(\.\d*)?$/.test(value)) return value;
  const [whole, fraction = ''] = value.split('.');
  const digits = whole + fraction;
  const point = whole.length + (reverse ? -2 : 2);
  const integer = point <= 0 ? '0' : digits.padEnd(point, '0').slice(0, point);
  const decimals = (
    '0'.repeat(Math.max(0, -point)) + digits.slice(Math.max(0, point))
  ).replace(/0+$/, '');
  return integer.replace(/^0+(?=\d)/, '') + (decimals ? '.' + decimals : '');
}

function PercentField({
  label,
  value,
  unit,
  change,
}: {
  label: string;
  value: string;
  unit: string;
  change: (raw: string) => void;
}) {
  const [draft, setDraft] = useState<string>();
  return (
    <Parameter
      name={label}
      label={label}
      unit={unit}
      value={draft ?? percentage(value)}
      change={(raw) => {
        if (!/^\d*(?:\.\d*)?$/.test(raw)) return;
        setDraft(raw);
        change(percentage(raw.startsWith('.') ? '0' + raw : raw, true));
      }}
      blur={() => setDraft(undefined)}
    />
  );
}

export function SelectionRules({
  rules,
  count,
  test,
  change,
}: {
  rules: Values;
  count: number;
  test: number;
  change: (rules: Values) => void;
}) {
  const { t } = useLocale();
  const aggregate = 'validation_minimum_folds' in rules;
  const confidence = 'validation_minimum_excess_lower_95' in rules;
  const base = {
    minimum_fills: rules.minimum_fills ?? 2,
    maximum_drawdown: rules.maximum_drawdown ?? '0.20',
  };
  function select(policy: string) {
    if (policy === 'each') {
      change(base);
      return;
    }
    const { validation_minimum_excess_lower_95: lower, ...rest } = rules;
    const extended = {
      validation_minimum_folds: 2,
      validation_minimum_fills: base.minimum_fills,
      validation_minimum_excess_folds: 1,
      final_minimum_bars: Math.max(2, test),
      final_minimum_fills: base.minimum_fills,
      ...rest,
    };
    change(
      policy === 'aggregate'
        ? extended
        : {
            ...extended,
            validation_minimum_folds: Math.max(
              12,
              Number(extended.validation_minimum_folds),
            ),
            validation_minimum_excess_lower_95: lower ?? '0',
          },
    );
  }
  function integer(key: string, label: string) {
    return (
      <Parameter
        name={key}
        label={label}
        unit=""
        value={String(rules[key] ?? '')}
        change={(raw) => {
          if (/^\d*$/.test(raw))
            change({ ...rules, [key]: raw === '' ? '' : Number(raw) });
        }}
      />
    );
  }
  return (
    <section className="selection-rules">
      <h2>{t('6 · How strategies qualify')}</h2>
      <h3>{t('Training')}</h3>
      <p>
        {t(
          'The highest net return wins among settings that meet both limits without rejected orders.',
        )}
      </p>
      <div className="plan-fields">
        {integer('minimum_fills', 'Minimum fills')}
        <PercentField
          label="Maximum drawdown"
          value={String(base.maximum_drawdown)}
          unit="%"
          change={(raw) => change({ ...rules, maximum_drawdown: raw })}
        />
      </div>
      <h3>{t('Validation')}</h3>
      <select
        aria-label={t('Validation policy')}
        value={confidence ? 'interval' : aggregate ? 'aggregate' : 'each'}
        onChange={(event) => select(event.target.value)}
      >
        <option value="each">{t('Every window and cost scenario')}</option>
        <option value="aggregate">{t('Aggregate by cost scenario')}</option>
        <option value="interval">{t('Aggregate with 95% interval')}</option>
      </select>
      <p>
        {t(
          aggregate
            ? 'Each scenario must be profitable and beat buy and hold across windows. Risk limits still apply per window.'
            : 'Each window must meet the same limits and earn a positive return at every cost level. Combined base returns must beat buy and hold.',
        )}
      </p>
      {aggregate && (
        <>
          {Math.max(
            Number(rules.validation_minimum_folds),
            Number(rules.validation_minimum_excess_folds),
          ) > count && (
            <p className="error">
              {t('Too few windows to pass')} · {count} /{' '}
              {Math.max(
                Number(rules.validation_minimum_folds),
                Number(rules.validation_minimum_excess_folds),
              )}
            </p>
          )}
          <div className="plan-fields">
            {integer('validation_minimum_folds', 'Minimum validation windows')}
            {integer('validation_minimum_fills', 'Minimum validation fills')}
            {integer(
              'validation_minimum_excess_folds',
              'Windows beating benchmark',
            )}
            {confidence && (
              <PercentField
                label="Minimum lower bound"
                value={String(rules.validation_minimum_excess_lower_95)}
                unit="pp"
                change={(raw) =>
                  change({ ...rules, validation_minimum_excess_lower_95: raw })
                }
              />
            )}
          </div>
          <h3>{t('Independent final test')}</h3>
          <div className="plan-fields">
            {integer('final_minimum_bars', 'Final sample minimum bars')}
            {integer('final_minimum_fills', 'Final sample minimum fills')}
          </div>
        </>
      )}
    </section>
  );
}
