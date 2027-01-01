import { useEffect, useState } from 'react';
import { useLocale } from './locale';
import { feeMarket } from './fee-profiles';
import { request } from './research-contract';
import type { Dataset } from './research-contract';

type Quote = {
  required_cash: string;
  shortfall: string;
  reference_price: string;
};

function valid(value: unknown): value is Quote {
  if (!value || typeof value !== 'object') return false;
  return ['required_cash', 'shortfall', 'reference_price'].every((key) => {
    const field: unknown = Reflect.get(value, key);
    return (
      typeof field === 'string' &&
      field.trim() !== '' &&
      Number.isFinite(Number(field)) &&
      Number(field) >= 0
    );
  });
}

export function EntryPreview({
  dataset,
  parameters,
}: {
  dataset?: Dataset;
  parameters: object;
}) {
  const { t, language } = useLocale();
  const body =
    dataset &&
    'initial_cash' in parameters &&
    'order_quantity' in parameters &&
    'costs' in parameters &&
    parameters.initial_cash &&
    parameters.order_quantity
      ? JSON.stringify({
          dataset_id: dataset.id,
          initial_cash: parameters.initial_cash,
          order_quantity: parameters.order_quantity,
          costs: parameters.costs,
        })
      : '';
  const [response, setResponse] = useState<{ body: string; quote?: Quote }>();
  useEffect(() => {
    if (!body) return;
    const controller = new AbortController();
    const { signal } = controller;
    const timer = setTimeout(async () => {
      try {
        const value = await request('fee-profiles/entry', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body,
          signal,
        });
        if (!signal.aborted)
          setResponse({ body, quote: valid(value) ? value : undefined });
      } catch {
        if (!signal.aborted) setResponse({ body });
      }
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [body]);
  if (!dataset || !body) return null;
  const currency = feeMarket(dataset) === 'spot-EUR' ? 'EUR' : 'USD';
  const format = new Intl.NumberFormat(language === 'es' ? 'es-ES' : 'en', {
    maximumFractionDigits: 8,
  });
  const amount = (text: string) =>
    (Number(text) > 0 && Number(text) < 1e-8
      ? '< ' + format.format(1e-8)
      : format.format(Number(text))) +
    ' ' +
    currency;
  const quote = response?.quote;
  return (
    <div className="purchase-preview">
      <p className="reading-note" role="status">
        {response?.body !== body ? (
          t('Estimating purchase…')
        ) : !quote ? (
          t('Purchase estimate unavailable. Check quantity and fees.')
        ) : (
          <>
            <span>
              {t('First close')} {amount(quote.reference_price)}
            </span>{' '}
            <span>
              {t('Purchase including costs')}{' '}
              <strong>{amount(quote.required_cash)}</strong>
            </span>
            {Number(quote.shortfall) > 0 && (
              <>
                <strong className="loss">
                  {t('Short by')} {amount(quote.shortfall)}
                </strong>
                <small>
                  {t(
                    'Orders may be rejected if cash is insufficient at execution.',
                  )}
                </small>
              </>
            )}
          </>
        )}
      </p>
      {response?.body === body && (!quote || Number(quote.shortfall) > 0) && (
        <button
          type="button"
          onClick={() => document.getElementById('position-size')?.focus()}
        >
          {t('Edit position')}
        </button>
      )}
    </div>
  );
}
