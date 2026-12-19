import { SelectionRules } from './selection-rules';
import { CommissionModel } from '../commission-model';
import { CostScenarios } from './cost-scenarios';
import { useRef, type ReactNode } from 'react';
import { useLocale } from '../locale';
import { Parameter } from '../parameter';
import { labels, type Estimate } from './estimate';
export function WindowPlan({
  preview,
  currency,
  children,
  bars,
  update,
}: {
  preview: Estimate;
  bars: number;
  children?: ReactNode;
  currency: 'EUR' | 'USD';
  update: (text: string) => void;
}) {
  const { t } = useLocale();
  const previousFees = useRef<Record<string, unknown>>({});
  const { value, plan, count, requiredWarmup, stress } = preview;
  const {
    training_bars: train,
    test_bars: test,
    gap_bars: gap,
    warmup_bars: warm,
  } = plan;
  const width = warm + train + gap + Math.min(count, 5) * test;
  const parameters =
    'parameters' in value &&
    value.parameters &&
    typeof value.parameters === 'object'
      ? value.parameters
      : {};
  const costs =
    'costs' in parameters &&
    parameters.costs &&
    typeof parameters.costs === 'object'
      ? parameters.costs
      : {};
  const rules =
    'rules' in value && value.rules && typeof value.rules === 'object'
      ? value.rules
      : {};
  const model =
    'sell_assessment_bps' in costs
      ? 'assessed'
      : 'commission_per_share' in costs
        ? 'shares'
        : 'notional';
  function edit(patch: object) {
    update(JSON.stringify({ ...value, ...patch }, null, 2));
  }
  function switchFees(next: string) {
    const current: Record<string, unknown> = { ...costs };
    const previous = previousFees.current;
    if (model === 'notional') previous.commission_bps = current.commission_bps;
    else
      for (const [key, val] of Object.entries(current))
        if (key !== 'commission_bps') previous[key] = val;
    const fees: Record<string, unknown> = {
      commission_bps:
        next === 'notional' ? (previous.commission_bps ?? '0') : '0',
      minimum_fee: current.minimum_fee,
      spread_bps: current.spread_bps,
      slippage_bps: current.slippage_bps,
    };
    if (next !== 'notional') {
      fees.commission_per_share = previous.commission_per_share ?? '0';
      fees.maximum_fee_bps = previous.maximum_fee_bps ?? '100';
    }
    if (next === 'assessed')
      Object.assign(fees, {
        sell_assessment_bps: previous.sell_assessment_bps ?? '0',
        sell_assessment_per_share: previous.sell_assessment_per_share ?? '0',
        maximum_sell_share_assessment:
          previous.maximum_sell_share_assessment ?? '0',
      });
    edit({ parameters: { ...parameters, costs: fees } });
  }
  const fields: Record<string, [string, string]> = {
    commission_bps: ['Commission', 'bps'],
    commission_per_share: ['Commission per share', currency],
    minimum_fee: ['Minimum fee', currency],
    maximum_fee_bps: ['Maximum commission', 'bps'],
    sell_assessment_bps: ['Sell assessment on notional', 'bps'],
    sell_assessment_per_share: ['Sell assessment per share', currency],
    maximum_sell_share_assessment: ['Per-share assessment cap', currency],
    spread_bps: ['Spread', 'bps'],
    slippage_bps: ['Slippage', 'bps'],
  };
  const settings = Object.entries(parameters).filter(
    ([name, v]) =>
      typeof v === 'string' &&
      ['initial_cash', 'order_quantity'].includes(name),
  );
  return (
    <section className="report plan">
      <div className="section-heading">
        <h2>{t('3 · Validation windows')}</h2>
        <span>
          {bars.toLocaleString()} {t('bars')}
        </span>
      </div>
      <div className="plan-fields">
        {Object.entries(labels).map(([key, label]) => (
          <Parameter
            key={key}
            name={key}
            label={label}
            unit="bars"
            min={key === 'test_bars' || key === 'training_bars' ? 2 : 0}
            max={Math.max(2, bars)}
            value={String(plan[key])}
            change={(raw) => {
              const count = Number(raw);
              if (Number.isSafeInteger(count) && count >= 0)
                update(
                  JSON.stringify(
                    { ...value, windows: { ...plan, [key]: count } },
                    null,
                    2,
                  ),
                );
            }}
          />
        ))}
      </div>
      {requiredWarmup > warm && (
        <div className="budget-warning" role="alert">
          {t('Minimum warm-up')} · {requiredWarmup} {t('bars')}
          <button
            type="button"
            onClick={() =>
              edit({ windows: { ...plan, warmup_bars: requiredWarmup } })
            }
          >
            {t('Apply minimum')}
          </button>
        </div>
      )}
      {count >= 2 ? (
        <>
          <p>
            {count} {t('complete windows ·')} {count * test}{' '}
            {t('validation bars')}{' '}
          </p>
          <div className="folds" aria-label={t('First validation windows')}>
            {Array.from({ length: Math.min(count, 5) }, (_, index) => (
              <div key={index}>
                <span>{index + 1}</span>
                <div
                  style={{
                    gridTemplateColumns: [
                      index * test,
                      warm,
                      train,
                      gap,
                      test,
                      width - warm - train - gap - (index + 1) * test,
                    ]
                      .map((n) => n + 'fr')
                      .join(' '),
                  }}
                >
                  <i />
                  <i className="warm" />
                  <i className="train" />
                  <i className="gap" />
                  <i className="test" />
                  <i />
                </div>
              </div>
            ))}
          </div>
          <div className="legend">
            <span>{t('Warm-up')}</span>
            <span>{t('Training')}</span>
            <span>{t('Gap')}</span>
            <span>{t('Validation')}</span>
          </div>
        </>
      ) : (
        <p className="error">
          {t('Two windows need at least')}{' '}
          {warm + Math.max(train, 2) + gap + 2 * Math.max(test, 2)}{' '}
          {t('bars. Training and validation each require at least two.')}{' '}
        </p>
      )}
      {settings.length > 0 && (
        <>
          <h2>{t('4 · Position sizing')}</h2>
          <div className="plan-fields">
            {settings.map(([key, current]) => (
              <Parameter
                key={key}
                name={key}
                label={
                  key === 'initial_cash' ? 'Starting cash' : 'Order quantity'
                }
                unit={
                  key === 'initial_cash'
                    ? currency
                    : currency === 'USD'
                      ? 'whole shares'
                      : 'units'
                }
                value={String(current)}
                min={key === 'order_quantity' && currency === 'USD' ? 1 : 0}
                change={(raw) =>
                  update(
                    JSON.stringify(
                      { ...value, parameters: { ...parameters, [key]: raw } },
                      null,
                      2,
                    ),
                  )
                }
              />
            ))}
          </div>
        </>
      )}
      <div>
        <h2>{t('5 · Execution costs')}</h2>
        {(currency === 'USD' || model !== 'notional') && (
          <CommissionModel model={model} change={switchFees} />
        )}
        <div className="plan-fields">
          {Object.entries(fields).map(([key, [label, unit]]) => {
            if (
              !(key in costs) ||
              (key === 'commission_bps' && model !== 'notional')
            )
              return null;
            return (
              <Parameter
                key={key}
                name={key}
                label={label}
                unit={unit}
                value={String((costs as Record<string, unknown>)[key])}
                change={(raw) =>
                  edit({
                    parameters: {
                      ...parameters,
                      costs: { ...costs, [key]: raw },
                    },
                  })
                }
              />
            );
          })}
        </div>
        {children}
        <CostScenarios items={stress} change={(stress) => edit({ stress })} />
      </div>
      <SelectionRules
        rules={{ ...rules }}
        test={test}
        count={count}
        change={(rules) => edit({ rules })}
      />
    </section>
  );
}
