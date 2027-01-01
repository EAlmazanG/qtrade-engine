import { useEffect, useRef, useState } from 'react';
import { FeePicker } from '../fee-picker';
import { estimateBps, type Market, type Costs } from '../fee-profiles';
import { useLocale } from '../locale';
import { Parameter } from '../parameter';
import { costPercent } from './contract';

const friction = { spread_bps: '0', slippage_bps: '0' };
type Props = {
  market: Market | null;
  dataset?: string;
  sharedTargets?: string;
  change: (cost: string) => void;
};
export function PatternFees(props: Props) {
  return props.market ? <ProfileFees {...props} market={props.market} /> : null;
}
function ProfileFees({
  market,
  sharedTargets,
  dataset,
  change,
}: Props & { market: Market }) {
  const { t, language } = useLocale();
  const [fees, setFees] = useState<Costs | null>(null);
  const [price, setPrice] = useState('');
  const [quantity, setQuantity] = useState('');
  const equity = market === 'us';
  const pending = useRef<AbortController | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => () => pending.current?.abort(), []);
  function update(next: Costs | null, p = price, q = quantity) {
    pending.current?.abort();
    setFees(next);
    setFailed(false);
    if (!next) return;
    change('');
    const sized =
      'commission_per_share' in next || Number(next.minimum_fee) > 0;
    if (sized && (!p || !q)) return;
    const controller = new AbortController();
    pending.current = controller;
    const { signal } = controller;
    const timer = setTimeout(() => {
      void estimateBps(
        market,
        next,
        sized ? p : undefined,
        sized ? q : undefined,
        signal,
      )
        .then((bps) => {
          if (!signal.aborted) change(costPercent(bps, language));
        })
        .catch(() => {
          if (!signal.aborted) setFailed(true);
        });
    }, 200);
    signal.addEventListener('abort', () => clearTimeout(timer), { once: true });
  }
  return (
    <>
      <FeePicker
        market={market}
        costs={fees ?? friction}
        apply={update}
        dataset={dataset}
        reference={
          fees &&
          ('commission_per_share' in fees || Number(fees.minimum_fee) > 0)
            ? { reference_price: price, quantity }
            : undefined
        }
        estimate
      />
      {!fees && (
        <small>
          {t('Enter a fixed percentage or choose a profile to estimate it.')}
        </small>
      )}
      {fees && (
        <>
          {('commission_per_share' in fees || Number(fees.minimum_fee) > 0) && (
            <small>
              {t(
                'Enter a typical order price and quantity to estimate the fee as a percentage.',
              )}
            </small>
          )}
          <div className="plan-fields">
            {('commission_per_share' in fees ||
              Number(fees.minimum_fee) > 0) && (
              <>
                <Parameter
                  name="price"
                  label="Reference price"
                  unit={equity ? 'USD' : market.slice(5)}
                  value={price}
                  change={(v) => {
                    setPrice(v);
                    update(fees, v);
                  }}
                />
                <Parameter
                  name="quantity"
                  label="Quantity"
                  unit={equity ? 'whole shares' : 'units'}
                  value={quantity}
                  change={(v) => {
                    setQuantity(v);
                    update(fees, price, v);
                  }}
                />
              </>
            )}
            <Parameter
              name="spread_bps"
              label="Spread"
              unit="bps"
              value={fees.spread_bps}
              change={(v) => update({ ...fees, spread_bps: v })}
            />
            <Parameter
              name="slippage_bps"
              label="Slippage"
              unit="bps per side"
              value={fees.slippage_bps}
              change={(v) => update({ ...fees, slippage_bps: v })}
            />
          </div>
          {sharedTargets && (
            <label className="rb-check">
              <input
                key={JSON.stringify([sharedTargets, fees, price, quantity])}
                type="checkbox"
                required
              />
              {t(
                'Use this fixed percentage for all assets. It is not recalculated per order.',
              )}
            </label>
          )}
          {failed && (
            <small role="alert">
              {t(
                'Could not estimate fees. Check the order and costs or enter a manual percentage.',
              )}
            </small>
          )}
          {!sharedTargets && (
            <small>
              {t(
                'Estimated at the same entry and exit price. The study uses one fixed percentage.',
              )}
            </small>
          )}
        </>
      )}
    </>
  );
}
