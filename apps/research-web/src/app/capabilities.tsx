'use client';
import { useRef, useState } from 'react';
import { useLocale } from './locale';
import { request } from './research-contract';

function strings(value: unknown): value is string[] {
  return (
    Array.isArray(value) && value.every((item) => typeof item === 'string')
  );
}

function matrix(value: unknown) {
  if (
    !value ||
    typeof value !== 'object' ||
    !('version' in value) ||
    value.version !== 1 ||
    !('histories' in value) ||
    !Array.isArray(value.histories) ||
    !value.histories.length
  )
    throw Error();
  return value.histories.map((item: unknown) => {
    if (!item || typeof item !== 'object') throw Error();
    const row = item as Record<string, unknown>;
    if (
      typeof row.name !== 'string' ||
      typeof row.timeframe !== 'string' ||
      !strings(row.instruments) ||
      !strings(row.backtests) ||
      !strings(row.experiments) ||
      !strings(row.paper) ||
      typeof row.patterns !== 'boolean'
    )
      throw Error();
    return {
      name: row.name,
      timeframe: row.timeframe,
      instruments: row.instruments,
      actions: [
        row.patterns,
        row.backtests.length > 0,
        row.experiments.length > 0,
        row.paper.length > 0,
      ],
    };
  });
}

export function Capabilities() {
  const { t } = useLocale();
  const dialog = useRef<HTMLDialogElement>(null);
  const [rows, setRows] = useState<ReturnType<typeof matrix> | null>();
  const labels = ['Patterns', 'Backtesting', 'Experiments', 'Paper bots'];
  async function load() {
    setRows(undefined);
    try {
      setRows(matrix(await request('datasets/capabilities')));
    } catch {
      setRows(null);
    }
  }
  return (
    <>
      <button
        className="support-link"
        aria-haspopup="dialog"
        type="button"
        onClick={() => {
          dialog.current?.showModal();
          if (!rows) void load();
        }}
      >
        {t('Compatibility')} <span aria-hidden="true">↗</span>
      </button>
      <dialog
        ref={dialog}
        className="config-dialog support-dialog"
        aria-labelledby="support-title"
      >
        <header>
          <h2 id="support-title">{t('Supported histories')}</h2>
          <button
            type="button"
            aria-label={t('Close')}
            onClick={() => dialog.current?.close()}
          >
            ×
          </button>
        </header>
        {rows === null ? (
          <p role="alert">
            {t('Could not load compatible histories.')}{' '}
            <button type="button" onClick={() => void load()}>
              {t('Retry')}
            </button>
          </p>
        ) : !rows ? (
          <p role="status">{t('Loading…')}</p>
        ) : (
          <>
            <table>
              <thead>
                <tr>
                  <th scope="col">{t('History')}</th>
                  {labels.map((label) => (
                    <th key={label} scope="col">
                      {t(label)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.name + row.timeframe}>
                    <th scope="row">
                      {t(row.name)} · {row.timeframe}
                      {row.instruments.length > 0 && (
                        <small>{row.instruments.join(' · ')}</small>
                      )}
                    </th>
                    {row.actions.map((supported, i) => (
                      <td key={labels[i]} data-supported={supported}>
                        <span aria-hidden="true">{supported ? '✓' : '—'}</span>
                        <span className="sr-only">
                          {t(supported ? 'Supported' : 'Unavailable')}
                        </span>
                        <span className="support-mobile">{t(labels[i])}</span>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            <p>
              {t(
                'Backtests simulate long positions only. Short signals and exit tests are exploratory.',
              )}
            </p>
            <small>
              {t(
                'Paper bots also require an approved candidate, compatible fees and an uninterrupted feed.',
              )}
            </small>
          </>
        )}
      </dialog>
    </>
  );
}
