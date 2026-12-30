import { useEffect, useState } from 'react';
import {
  providers,
  readStatus,
  type ConnectionStatus,
} from './connections/providers';
import { useLocale } from './locale';

function DataPlans() {
  const { t } = useLocale();
  const [status, setStatus] = useState<ConnectionStatus | null>();
  useEffect(() => {
    const controller = new AbortController();
    void fetch('/api/local/connections', {
      cache: 'no-store',
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        return readStatus(await response.json());
      })
      .then(setStatus)
      .catch(() => {
        if (!controller.signal.aborted) setStatus(null);
      });
    return () => controller.abort();
  }, []);
  return (
    <>
      {providers.map((provider) => (
        <div key={provider.id}>
          <a href={provider.pricing} target="_blank" rel="noreferrer">
            {provider.name} ↗
          </a>
          <small>
            {t(
              status === undefined
                ? 'Loading…'
                : status === null
                  ? 'Status unavailable'
                  : status[provider.id]
                    ? 'Saved for this session'
                    : 'Not connected',
            )}
          </small>
          <span>{t(provider.plan)}</span>
        </div>
      ))}
    </>
  );
}

export function FeeReference() {
  const { t } = useLocale();
  const [open, setOpen] = useState(false);
  return (
    <details
      className="fee-reference"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>{t('Trading fees and data plans')}</summary>
      {open && (
        <>
          <div>
            <a
              href="https://www.kraken.com/pro/fees"
              target="_blank"
              rel="noreferrer"
            >
              Kraken Pro Spot ↗
            </a>
            <small>{t('Public data')}</small>
            <span>{t('Entry tier · Maker 0.40% / Taker 0.80%')}</span>
          </div>
          <div>
            <a
              href="https://www.interactivebrokers.com/en/pricing/commissions-stocks.php"
              target="_blank"
              rel="noreferrer"
            >
              IBKR Pro ↗
            </a>
            <small>{t('US stocks and ETFs')}</small>
          </div>
          <DataPlans />
          <small>
            {t('Data subscriptions are separate from trading fees.')}
          </small>
        </>
      )}
    </details>
  );
}
