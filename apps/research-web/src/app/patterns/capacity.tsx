import { useEffect, useState } from 'react';
import { useLocale } from '../locale';
import { request } from '../research-contract';
import { obj } from './contract';

function readCapacity(v: unknown) {
  if (
    !obj(v) ||
    !Array.isArray(v.checks) ||
    !v.checks.length ||
    typeof v.minimum_blocks !== 'number' ||
    typeof v.minimum_pairs !== 'number' ||
    typeof v.family_size !== 'number'
  )
    throw Error();
  const contexts = v.contexts ?? [];
  if (!Array.isArray(contexts)) throw Error();
  const shortages = contexts.flatMap((item: unknown) => {
    if (
      !obj(item) ||
      typeof item.instrument !== 'string' ||
      typeof item.timeframe !== 'string' ||
      typeof item.additional_bars !== 'number' ||
      !Number.isSafeInteger(item.additional_bars) ||
      item.additional_bars < 0
    )
      throw Error();
    return item.additional_bars
      ? [
          {
            symbol: item.instrument,
            unit: item.timeframe,
            missing: item.additional_bars,
          },
        ]
      : [];
  });
  const rows = v.checks.map((row: unknown) => {
    if (
      !obj(row) ||
      typeof row.instrument !== 'string' ||
      typeof row.frame !== 'string' ||
      typeof row.horizon !== 'number' ||
      typeof row.max_blocks !== 'number' ||
      typeof row.max_pairs !== 'number' ||
      (row.minimum_bars !== null && typeof row.minimum_bars !== 'number') ||
      (row.additional_bars !== null &&
        typeof row.additional_bars !== 'number') ||
      (row.review_feasible !== undefined &&
        typeof row.review_feasible !== 'boolean') ||
      typeof row.feasible !== 'boolean'
    )
      throw Error();
    return {
      symbol: row.instrument,
      frame: row.frame,
      horizon: row.horizon,
      blocks: row.max_blocks,
      groups: typeof row.max_groups === 'number' ? row.max_groups : undefined,
      reviewShortage:
        typeof row.review_additional_bars === 'number'
          ? row.review_additional_bars
          : null,
      pairs: row.max_pairs,
      minimum: row.minimum_bars,
      shortage: row.additional_bars,
      feasible: row.feasible,
      review: row.review_feasible,
    };
  });
  return {
    rows,
    shortages,
    blocks: v.minimum_blocks,
    pairs: v.minimum_pairs,
    family: v.family_size,
    validation: v.partition === 'validation',
  };
}

export function Capacity({ body, unit }: { body: string; unit: string }) {
  const { t, language } = useLocale();
  const [value, setValue] = useState<ReturnType<typeof readCapacity> | null>();
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const timer = setTimeout(() => {
      void request('patterns/capacity', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body,
        signal,
      })
        .then(readCapacity)
        .then((result) => {
          if (!signal.aborted) setValue(result);
        })
        .catch(() => {
          if (!signal.aborted) setValue(null);
        });
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [body]);
  if (!value)
    return (
      <small role="status">
        {t(value === null ? 'Sample check unavailable' : 'Checking sample…')}
      </small>
    );
  const { rows, blocks, pairs } = value;
  const possible = rows.filter((x) => x.feasible).length;
  const bestBlocks = Math.max(...rows.map((x) => x.blocks));
  const grouped = value.validation && rows.every((x) => x.groups !== undefined);
  const reviewable = rows.filter(
    (x) => x.feasible && (x.review ?? (x.groups ?? 0) >= blocks),
  ).length;
  const bestPairs = Math.max(...rows.map((x) => x.pairs));
  return (
    <details className="lab-capacity">
      <summary>
        <strong>
          {t(
            !possible
              ? 'Descriptive only'
              : grouped && !reviewable
                ? 'Screening only'
                : (grouped ? reviewable : possible) === rows.length
                  ? 'Sample size check passed'
                  : 'Limited sample',
          )}
        </strong>
        {' · '}
        {value.shortages.length
          ? t('Insufficient context history')
          : !possible && bestBlocks < blocks
            ? bestBlocks + ' / ' + blocks + ' ' + t('required blocks')
            : !possible && bestPairs < pairs
              ? bestPairs + ' / ' + pairs + ' ' + t('required pairs')
              : grouped
                ? reviewable +
                  ' / ' +
                  rows.length +
                  ' ' +
                  t('eligible for review by size')
                : possible + ' / ' + rows.length + ' ' + t('feasible settings')}
      </summary>
      {value.shortages.map((item) => (
        <p key={item.symbol + item.unit}>
          {t('Context')} · {item.symbol} · {item.unit} · {t('Bars needed')}{' '}
          {item.missing.toLocaleString(language)}
        </p>
      ))}
      <p>
        {t(value.validation ? 'Validation sample' : 'Full sample')} ·{' '}
        {value.family.toLocaleString(language)} {t('tests')} · {t('Minimum')}{' '}
        {blocks} {t('blocks')} / {pairs} {t('matched pairs')}
      </p>
      {grouped && (
        <p>
          {t('Grouped sign check')} · {reviewable} / {rows.length}{' '}
          {t('feasible settings')} · {blocks} {t('groups required')}
        </p>
      )}
      <small>
        {t(
          'These estimates assume ideal matching. Gaps, ties and missing signals can require more history.',
        )}
      </small>
      <div tabIndex={0} role="region" aria-label={t('Sample size')}>
        <table>
          <thead>
            <tr>
              {[
                'Asset',
                'Timeframe',
                'Horizon',
                'Max. blocks',
                ...(grouped ? ['Max. groups'] : []),
                'Max. pairs',
                'Min. total bars',
                'Bars needed',
                ...(grouped ? ['Extra bars for review'] : []),
              ].map((key) => (
                <th key={key}>{t(key)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((x) => (
              <tr key={[x.symbol, x.frame, x.horizon].join(':')}>
                <td>
                  <span className="capacity-label" aria-hidden="true">
                    {t('Asset')}
                  </span>
                  {x.symbol}
                </td>
                <td>
                  <span className="capacity-label" aria-hidden="true">
                    {t('Timeframe')}
                  </span>
                  {x.frame === 'base' ? unit : x.frame}
                </td>
                <td>
                  <span className="capacity-label" aria-hidden="true">
                    {t('Horizon')}
                  </span>
                  {x.horizon} × {unit}
                </td>
                <td>
                  <span className="capacity-label" aria-hidden="true">
                    {t('Max. blocks')}
                  </span>
                  {x.blocks}
                  {x.blocks < blocks ? ' ↓' : ''}
                </td>
                {grouped && (
                  <td>
                    <span className="capacity-label" aria-hidden="true">
                      {t('Max. groups')}
                    </span>
                    {x.groups}
                    {(x.groups ?? 0) < blocks ? ' ↓' : ''}
                  </td>
                )}
                <td>
                  <span className="capacity-label" aria-hidden="true">
                    {t('Max. pairs')}
                  </span>
                  {x.pairs}
                  {x.pairs < pairs ? ' ↓' : ''}
                </td>
                {x.minimum === null || x.shortage === null ? (
                  <td colSpan={2}>{t('Window exceeds block')}</td>
                ) : (
                  <>
                    <td>
                      <span className="capacity-label" aria-hidden="true">
                        {t('Min. total bars')}
                      </span>
                      {x.minimum.toLocaleString(language)}
                    </td>
                    <td>
                      <span className="capacity-label" aria-hidden="true">
                        {t('Bars needed')}
                      </span>
                      {x.shortage.toLocaleString(language)}
                    </td>
                  </>
                )}
                {grouped && (
                  <td>
                    <span className="capacity-label" aria-hidden="true">
                      {t('Extra bars for review')}
                    </span>
                    {x.reviewShortage?.toLocaleString(language) ?? '—'}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
