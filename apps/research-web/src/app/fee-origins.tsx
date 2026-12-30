import { useEffect, useState } from 'react';
import { request } from './research-contract';
import { useLocale } from './locale';

function object(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value);
}
function sources(data: unknown) {
  if (!Array.isArray(data)) throw Error();
  return data.flatMap((entry: unknown) => {
    if (
      !object(entry) ||
      !object(entry.profiles) ||
      typeof entry.digest !== 'string'
    )
      throw Error();
    const digest = entry.digest;
    return Object.entries(entry.profiles).map(([id, item]) => {
      if (
        !object(item) ||
        !object(item.profile) ||
        !object(item.choice) ||
        typeof item.instrument !== 'string' ||
        typeof item.profile.name !== 'string'
      )
        throw Error();
      const { quantity, reference_price } = item.choice;
      return {
        id: digest + id,
        name: item.profile.name,
        instrument: item.instrument,
        size:
          typeof quantity === 'string' && typeof reference_price === 'string'
            ? quantity + ' × ' + reference_price
            : null,
        rate: typeof item.cost_bps === 'string' ? item.cost_bps : null,
        shared: Array.isArray(item.shared_with),
      };
    });
  });
}

export function FeeOrigins({
  kind,
  id,
}: {
  kind: 'patterns' | 'runs' | 'experiments';
  id: string;
}) {
  const { t } = useLocale();
  const [open, setOpen] = useState(false);
  const [attempt, retry] = useState(0);
  const [rows, setRows] = useState<ReturnType<typeof sources> | null>();
  const path = 'fee-profiles/origins/' + kind + '/' + id;
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const { signal } = controller;
    void request(path, { signal })
      .then(sources)
      .then((data) => {
        if (!signal.aborted) setRows(data);
      })
      .catch(() => {
        if (!signal.aborted) setRows(null);
      });
    return () => controller.abort();
  }, [open, path, attempt]);
  return (
    <details
      className="reading-note"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>{t('Fee profile history')}</summary>
      {rows === null ? (
        <button
          onClick={() => {
            setRows(undefined);
            retry((n) => n + 1);
          }}
        >
          {t('Retry')}
        </button>
      ) : !rows ? (
        <p role="status">{t('Loading…')}</p>
      ) : !rows.length ? (
        <p>{t('No profile recorded for this result.')}</p>
      ) : (
        <>
          {rows.map((x) => (
            <p key={x.id}>
              <strong>{x.instrument}</strong> · {x.name}
              {x.size && ' · ' + x.size}
              {x.rate && ' · ' + x.rate + ' ' + t('bps')}
              {x.shared && ' · ' + t('Shared rate')}
            </p>
          ))}
          <a href={'/api/research/' + path} download={id + '-fees.json'}>
            {t('Download fee details')}
          </a>
        </>
      )}
    </details>
  );
}
