import { useEffect, useState } from 'react';
import {
  providers,
  readStatus,
  type ConnectionStatus,
} from './connections/providers';
import { useLocale } from './locale';
import type { Dataset } from './research-contract';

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

export function FeeReference({
  dataset,
  apply,
}: {
  dataset: Dataset | undefined;
  apply: (commissionBps: string) => void;
}) {
  const { t } = useLocale();
  const [open, setOpen] = useState(false);
  const kraken =
    dataset?.source_format === 'kraken-ohlcvt' ||
    dataset?.source_format === 'kraken-ohlc-rest';
  return (
    <details
      className="fee-reference"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>{t('Fee schedule')}</summary>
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
            {kraken && (
              <button type="button" onClick={() => apply('80')}>
                {t('Apply')} 80 {t('bps taker commission')}
              </button>
            )}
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
