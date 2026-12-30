import { useEffect, useState } from 'react';
import { useLocale } from '../locale';
import { marketLabel } from '../market-name';
import { request, type Dataset } from '../research-contract';
import { readHistory, type Job } from './contract';

export function ExperimentHistory({
  catalog,
  current,
  open,
}: {
  catalog: Dataset[];
  current?: Job;
  open: (id: string) => void;
}) {
  const { t } = useLocale();
  const [rows, setRows] = useState<Job[]>(current ? [current] : []);
  const [page, setPage] = useState({ after: '' });
  const [next, setNext] = useState('');
  const [status, setStatus] = useState<'loading' | 'ready' | 'failed'>(
    'loading',
  );
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void request('experiments' + (page.after ? '?after=' + page.after : ''), {
      signal,
    })
      .then(readHistory)
      .then((result) => {
        if (signal.aborted) return;
        if (result.next && result.next <= page.after) throw Error();
        setRows((previous) => [
          ...new Map(
            [...previous, ...result.items].map((r) => [r.id, r]),
          ).values(),
        ]);
        setNext(result.next);
        setStatus('ready');
      })
      .catch(() => {
        if (!signal.aborted) setStatus('failed');
      });
    return () => controller.abort();
  }, [page]);
  const instruments = new Map(catalog.map((x) => [x.id, x.instrument]));
  return (
    <div className="study-history">
      {rows.map((item) => {
        const instrument = item.dataset_id && instruments.get(item.dataset_id);
        return (
          <button
            type="button"
            key={item.id}
            aria-pressed={current?.id === item.id}
            onClick={() => open(item.id)}
          >
            <span>
              <strong>
                {instrument ? marketLabel(instrument) : t('Experiment')}
              </strong>
              <small>
                {item.created_at &&
                  item.created_at.slice(0, 16).replace('T', ' ') + ' UTC · '}
                <code title={item.id}>{item.id.slice(0, 12)}</code>
              </small>
            </span>
            <span>
              {t(item.status)}
              <small>
                {item.completed_replays} / {item.planned_replays}{' '}
                {t('planned replays')}
              </small>
            </span>
          </button>
        );
      })}
      {status === 'loading' && <p role="status">{t('Loading experiments…')}</p>}
      {status === 'failed' && (
        <p role="alert">{t('Experiment request failed')}</p>
      )}
      {status === 'ready' && !rows.length && (
        <p>{t('No saved experiments.')}</p>
      )}
      {status !== 'loading' && (next || status === 'failed') && (
        <button
          type="button"
          onClick={() => {
            setStatus('loading');
            setPage({ after: status === 'failed' ? page.after : next });
          }}
        >
          {t(status === 'failed' ? 'Retry' : 'Load more')}
        </button>
      )}
    </div>
  );
}
