import { useEffect, useState } from 'react';
import { useLocale } from '../locale';
import { frame } from '../market-selector';
import { marketLabel, matchesSearch } from '../market-name';
import { request, type Dataset } from '../research-contract';
import { verdict } from './decisions';
import { readHistory, readReport, type Job } from './contract';

function Outcome({ id }: { id: string }) {
  const { t } = useLocale();
  const [value, setValue] = useState('');
  async function load() {
    setValue('Loading…');
    try {
      const report = readReport(await request('experiments/' + id + '/report'));
      if (report.experiment_id !== id) throw Error();
      setValue(verdict(report));
    } catch {
      setValue('Experiment request failed');
    }
  }
  return (
    <div className="history-verdict">
      {(!value || value === 'Experiment request failed') && (
        <button
          type="button"
          aria-label={
            t(value ? 'Retry' : 'Check validation') + ' ' + id.slice(0, 8)
          }
          onClick={() => void load()}
        >
          {t(value ? 'Retry' : 'Check validation')}
        </button>
      )}
      <span role="status">{value && t(value)}</span>
    </div>
  );
}

export function ExperimentHistory({
  catalog,
  current,
  query,
  setQuery,
  open,
}: {
  catalog: Dataset[];
  current?: Job;
  query: string;
  setQuery: (query: string) => void;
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

  const series = new Map(catalog.map((x) => [x.id, x]));
  function identity(item: Job) {
    const dataset = item.dataset_id ? series.get(item.dataset_id) : undefined;
    return dataset
      ? marketLabel(dataset.instrument) + ' · ' + frame(dataset)
      : t('Experiment');
  }
  const visible = rows.filter((item) =>
    matchesSearch(
      [identity(item), item.id, item.created_at, t(item.status)].join(' '),
      query,
    ),
  );
  return (
    <div className="study-history">
      {rows.length > 0 && (
        <div className="run-library-heading">
          <h2>{t('Saved experiments')}</h2>
          <div className="run-search">
            <input
              type="search"
              aria-label={t('Filter loaded experiments')}
              placeholder={t('Symbol, date or ID')}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
            <small aria-live="polite">
              {visible.length} / {rows.length} {t('loaded')}
            </small>
          </div>
        </div>
      )}
      {rows.length > 0 && !visible.length && (
        <p className="empty">{t('No matches in loaded experiments.')}</p>
      )}
      {visible.map((item) => {
        return (
          <div className="study-record" key={item.id}>
            <button
              type="button"
              aria-pressed={current?.id === item.id}
              onClick={() => open(item.id)}
            >
              <span>
                <strong>{identity(item)}</strong>
                <small>
                  {item.created_at &&
                    item.created_at.slice(0, 16).replace('T', ' ') + ' UTC · '}
                  <code title={item.id}>{item.id.slice(0, 12)}</code>
                </small>
              </span>
              <span>
                <span className="job-state">{t(item.status)}</span>
                <small>
                  {item.completed_replays} / {item.planned_replays}{' '}
                  {t('planned replays')}
                  {item.status === 'completed' &&
                    item.planned_replays > item.completed_replays && (
                      <>
                        {' '}
                        · {item.planned_replays - item.completed_replays}{' '}
                        {t('skipped')}
                      </>
                    )}
                </small>
              </span>
            </button>
            {item.status === 'completed' && <Outcome id={item.id} />}
          </div>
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
