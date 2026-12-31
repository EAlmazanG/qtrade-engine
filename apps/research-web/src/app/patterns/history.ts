import { useEffect, useRef, useState } from 'react';
import { schedulePoll } from '../poll';
import { request } from '../research-contract';
import { jobs, type Job } from './contract';

const pageSize = 50;

async function page(query: string, signal: AbortSignal) {
  return jobs(await request('patterns' + query, { signal }));
}

export function useStudyHistory(active?: Job) {
  const [history, setHistory] = useState<Job[]>([]);
  const latest = useRef<Job[]>([]);
  const [more, setMore] = useState(false);
  const [older, setOlder] = useState('');
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);
  const [pageFailed, setPageFailed] = useState(false);
  const [attempt, retry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function refresh() {
      try {
        const previous = latest.current;
        const head = previous[0];
        const fresh = await page(head ? '?after=' + head.id : '', signal);
        if (head && fresh.some((x) => x.id === head.id))
          throw Error('Repeated history cursor');
        const pending = previous.filter((x) => x.status !== 'completed');
        const changes = new Map<string, Job>();
        for (let i = 0; i < pending.length; i += pageSize) {
          const query = pending
            .slice(i, i + pageSize)
            .map((x) => 'watch=' + x.id)
            .join('&');
          for (const item of await page('?' + query, signal))
            changes.set(item.id, item);
        }
        if (signal.aborted) return;
        if (!head) setMore(fresh.length === pageSize);
        if (fresh.length || changes.size) {
          latest.current = [
            ...fresh,
            ...latest.current.map((x) => changes.get(x.id) ?? x),
          ];
          setHistory(latest.current);
        }
        setFailed(false);
        schedulePoll(
          signal,
          head && fresh.length === pageSize ? 0 : 5000,
          refresh,
        );
      } catch {
        if (!signal.aborted) setFailed(true);
        schedulePoll(signal, 5000, refresh);
      }
    }
    void refresh();
    return () => controller.abort();
  }, [active?.id, active?.status, attempt]);

  useEffect(() => {
    if (!older) return;
    const controller = new AbortController();
    const { signal } = controller;
    void page('?before=' + older, signal)
      .then((rows) => {
        if (signal.aborted) return;
        if (rows.some((x) => x.id === older))
          throw Error('Repeated history cursor');
        latest.current = [...latest.current, ...rows];
        setHistory(latest.current);
        setMore(rows.length === pageSize);
        setLoading(false);
        setOlder('');
        setPageFailed(false);
      })
      .catch(() => {
        if (!signal.aborted) {
          setPageFailed(true);
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [older, attempt]);

  function loadMore() {
    setLoading(true);
    if (pageFailed) retry((n) => n + 1);
    else setOlder(history.at(-1)?.id ?? '');
  }
  return {
    history,
    more,
    loading,
    loadMore,
    historyFailed: failed || pageFailed,
    retryHistory: () => {
      if (pageFailed) setLoading(true);
      retry((n) => n + 1);
    },
  };
}
