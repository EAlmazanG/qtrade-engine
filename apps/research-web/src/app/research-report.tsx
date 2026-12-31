'use client';

import { FeeOrigins } from './fee-origins';
import { marketLabel } from './market-name';
import { TradeChart, tradeFor, barAt } from './trade-chart';
import { exactDecimal, useLocale } from './locale';
import { Metric } from './metric';
import { EquityChart } from './equity-chart';
import { useRef, useState, useMemo } from 'react';
import { Guide, Pager } from './visual';
import Link from 'next/link';
import type { Report } from './research-contract';

function UtcTime({ stamp }: { stamp: string }) {
  return (
    <time dateTime={stamp}>
      {stamp.replace('T', ' ').replace(/(Z|\+00:00)$/, '')}
    </time>
  );
}

export function ResearchReport({ report }: { report: Report }) {
  const { t, language } = useLocale();
  const decimal = new Intl.NumberFormat(language, { maximumFractionDigits: 8 });
  const percentage = new Intl.NumberFormat(language, {
    style: 'percent',
    maximumFractionDigits: 4,
  });

  function display(value: string, formatter = decimal): string {
    const numeric = Number(value);
    return Number.isFinite(numeric) ? formatter.format(numeric) : value;
  }

  const exact = (value: string) => exactDecimal(value, language);
  const { result, terminal } = report;
  const closed = useMemo(
    () =>
      terminal?.closed_trades ??
      result.fills.reduce(
        (count, item) => count + Number(item.signal.side === 'sell'),
        0,
      ),
    [result.fills, terminal],
  );
  const reasons = useMemo(() => {
    const counts = new Map<string, number>();
    for (const { reason } of result.rejections ?? [])
      counts.set(reason, (counts.get(reason) ?? 0) + 1);
    return [...counts];
  }, [result.rejections]);
  const { currency } = report.manifest;
  const [side, setSide] = useState('');
  const [date, setDate] = useState('');
  const [start, setStart] = useState(0);
  const [rejectedStart, setRejectedStart] = useState(0);
  const [selected, setSelected] = useState(0);
  const fills = useMemo(
    () =>
      result.fills.filter(
        (fill) =>
          (!side || fill.signal.side === side) &&
          fill.filled_at.startsWith(date),
      ),
    [result.fills, side, date],
  );
  const fill = fills[selected];
  const assessed = useMemo(
    () => result.fills.some((fill) => fill.sell_assessments !== undefined),
    [result.fills],
  );
  const rejected = result.rejections ?? [];
  const pending = result.pending_signal;
  const outcomes =
    result.fills.length + rejected.length + Number(Boolean(pending));
  const points = result.equity_curve;
  const trade = useMemo(
    () =>
      fill ? tradeFor(result.fills, result.fills.indexOf(fill)) : undefined,
    [fill, result.fills],
  );
  const close = fill
    ? Math.min(points.length - 1, barAt(points, fill.filled_at))
    : points.length - 1;
  const detail = useRef<HTMLDialogElement>(null);
  const [inspecting, setInspecting] = useState(false);
  function inspect(index: number, row: HTMLTableRowElement) {
    row.querySelector('button')?.focus({ preventScroll: true });
    setSelected(index);
    setInspecting(true);
    detail.current?.showModal();
  }
  function select(index: number) {
    setSelected(index);
    setStart(Math.floor(index / 25) * 25);
  }
  return (
    <article className="report">
      <div className="section-heading">
        <h2>{t('Run report')}</h2>
        <div className="report-actions">
          <Link href={`/compare?left=${report.run_id}`}>
            {t('Compare run')}
          </Link>
          <a
            href={`/api/research/runs/${report.run_id}/report`}
            download={`${report.run_id}.json`}
          >
            {t('Download JSON')}{' '}
          </a>
        </div>
      </div>
      <div className="run-id">
        <strong>{marketLabel(report.manifest.instrument)}</strong>{' '}
        {report.manifest.strategy && (
          <span>
            {t(report.manifest.strategy)} {report.manifest.settings}
          </span>
        )}
        <details className="run-reference">
          <summary>
            {t('Run ID')} · {report.run_id.slice(0, 8)}
          </summary>
          <code>{report.run_id}</code>
        </details>
      </div>
      <FeeOrigins
        key={'fees-' + report.run_id}
        kind="runs"
        id={report.run_id}
      />

      <dl className="metrics">
        <div>
          <dt>
            <Metric name="Net return" />
          </dt>
          <dd className={Number(result.net_return) < 0 ? 'loss' : 'gain'}>
            {display(result.net_return, percentage)}
          </dd>
        </div>
        <div>
          <dt>
            <Metric name="Max drawdown" />
          </dt>
          <dd>{display(result.max_drawdown, percentage)}</dd>
        </div>
        <div>
          <dt>
            <Metric name="Gross P&amp;L" />
          </dt>
          <dd>
            {display(result.gross_pnl)} {currency}
          </dd>
        </div>
        <div>
          <dt>
            <Metric name="Net P&amp;L" />
          </dt>
          <dd>
            {display(result.net_pnl)} {currency}
          </dd>
        </div>
        <div>
          <dt>
            <Metric name="Total costs" />
          </dt>
          <dd>
            {display(result.total_cost)} {currency}
          </dd>
        </div>
      </dl>
      {terminal && Number(terminal.quantity) > 0 && (
        <p className="reading-note">
          <strong>
            {t('Open at the end')} · {display(terminal.quantity)} ×{' '}
            {display(terminal.mark)} {currency}
          </strong>
          {' · '}
          {t('Estimated exit cost')} {display(terminal.exit_cost)} {currency}
          {' · '}
          {t('Return if sold at the last close')}{' '}
          {terminal.liquidation_return === null
            ? t('Insufficient cash')
            : display(terminal.liquidation_return, percentage)}
        </p>
      )}
      <Guide
        title="Net equity"
        text="Select a fill to see the next closing balance."
      />
      <EquityChart points={points} currency={currency} initial={close} />
      <p className="series-limits">
        <span>{result.equity_curve[0]?.closed_at}</span>
        <span>{result.equity_curve.at(-1)?.closed_at}</span>
      </p>
      <h3>{t('Executions')}</h3>
      {outcomes > 0 && (
        <div className="outcomes">
          <span>
            {t('Closed trades')} {closed} · {t('Filled orders')}{' '}
            {result.fills.length} · {t('Rejected orders')} {rejected.length} ·{' '}
            {t('Pending orders')} {pending ? 1 : 0}
          </span>
          <div aria-hidden="true">
            <i style={{ flex: result.fills.length }} />
            <i style={{ flex: rejected.length }} />
            <i style={{ flex: pending ? 1 : 0 }} />
          </div>
        </div>
      )}
      {result.fills.length ? (
        <>
          <div className="page-controls">
            <label>
              {t('Side')}{' '}
              <select
                aria-label={t('Side')}
                value={side}
                onChange={(event) => {
                  setSide(event.target.value);
                  select(0);
                }}
              >
                <option value="">{t('All sides')}</option>
                <option value="buy">{t('Buy')}</option>
                <option value="sell">{t('Sell')}</option>
              </select>
            </label>
            <label>
              {t('Fill date (UTC)')}{' '}
              <input
                type="date"
                value={date}
                onChange={(event) => {
                  setDate(event.target.value);
                  select(0);
                }}
              />
            </label>
            <button
              type="button"
              onClick={() => {
                setDate('');
                setSide('');
                select(0);
              }}
            >
              {t('Clear filters')}{' '}
            </button>
          </div>
          {fill ? (
            <>
              <dialog
                ref={detail}
                className="config-dialog fill-dialog"
                aria-label={t('Fill details')}
                onClose={(event) => {
                  if (!event.currentTarget.open) setInspecting(false);
                }}
                onClick={(event) => {
                  if (event.target === event.currentTarget)
                    detail.current?.close();
                }}
              >
                <div className="fill-detail">
                  <header>
                    <h3>{t('Fill details')}</h3>
                    <button
                      type="button"
                      onClick={() => detail.current?.close()}
                    >
                      {t('Close ×')}
                    </button>
                  </header>
                  {inspecting && (
                    <>
                      <div className="page-controls trade-navigation">
                        <button
                          disabled={!selected}
                          onClick={() => setSelected(selected - 1)}
                        >
                          {t('← Previous fill')}{' '}
                        </button>
                        <strong>
                          {selected + 1} {t('of')} {fills.length} ·{' '}
                          {t(fill.signal.side)} {exact(fill.quantity)}{' '}
                          {report.manifest.instrument}
                        </strong>
                        <button
                          disabled={selected + 1 === fills.length}
                          onClick={() => setSelected(selected + 1)}
                        >
                          {t('Next fill →')}{' '}
                        </button>
                      </div>
                      {trade && points.length > 0 && (
                        <TradeChart
                          key={fill.filled_at}
                          side={fill.signal.side}
                          runId={report.run_id}
                          points={points}
                          trade={trade}
                          currency={currency}
                        />
                      )}
                      <dl className="trace">
                        <div>
                          <dt>
                            <Metric name="Signal · UTC" />
                          </dt>
                          <dd>
                            <UtcTime stamp={fill.signal.available_at} />
                          </dd>
                        </div>
                        <div>
                          <dt>
                            <Metric name="Filled · UTC" />
                          </dt>
                          <dd>
                            <UtcTime stamp={fill.filled_at} />
                          </dd>
                        </div>
                        <div>
                          <dt>
                            <Metric
                              term="Reference → fill"
                              name={`Reference → fill · ${currency}`}
                            />
                          </dt>
                          <dd>
                            {exact(fill.reference_price)} → {exact(fill.price)}
                          </dd>
                        </div>
                        <div>
                          <dt>
                            <Metric
                              term="Commission"
                              name={`Commission · ${currency}`}
                            />
                          </dt>
                          <dd>{exact(fill.commission)}</dd>
                        </div>
                        {fill.sell_assessments !== undefined && (
                          <div>
                            <dt>
                              <Metric
                                term="Sell assessments"
                                name={`Sell assessments · ${currency}`}
                              />
                            </dt>
                            <dd>{exact(fill.sell_assessments)}</dd>
                          </div>
                        )}
                        <div>
                          <dt>
                            <Metric
                              term="Cash after"
                              name={`Cash after · ${currency}`}
                            />
                          </dt>
                          <dd>{exact(fill.cash_after)}</dd>
                        </div>
                        <div>
                          <dt>
                            <Metric name="Position after · units" />
                          </dt>
                          <dd>{exact(fill.quantity_after ?? '—')}</dd>
                        </div>
                      </dl>
                    </>
                  )}
                </div>
              </dialog>
              <div
                className="table-scroll fill-ledger"
                tabIndex={0}
                aria-label={t('Execution ledger')}
                role="region"
              >
                <table>
                  <thead>
                    <tr>
                      {[
                        'Inspect',
                        'Filled at (UTC)',
                        'Side',
                        'Quantity',
                        `Price · ${currency}`,
                        `Commission (${currency})`,
                        ...(assessed ? [`Sell assessments (${currency})`] : []),
                      ].map((label) => (
                        <th key={label} scope="col">
                          {t(label)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {fills.slice(start, start + 25).map((fill, i) => (
                      <tr
                        key={fill.filled_at}
                        onClick={(event) =>
                          inspect(start + i, event.currentTarget)
                        }
                      >
                        <td>
                          <button type="button" aria-haspopup="dialog">
                            <span>{t('Fill')}</span> {start + i + 1}
                          </button>
                        </td>
                        <td>
                          <time dateTime={fill.filled_at}>
                            {fill.filled_at.slice(0, 10)}{' '}
                            <span>{fill.filled_at.slice(11, 19)}</span>
                          </time>
                        </td>
                        <td>{t(fill.signal.side)}</td>
                        <td>{exact(fill.quantity)}</td>
                        <td>{exact(fill.price)}</td>
                        <td>{exact(fill.commission)}</td>
                        {assessed && (
                          <td>{exact(fill.sell_assessments ?? '—')}</td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pager
                count={fills.length}
                size={25}
                start={start}
                move={select}
              />
            </>
          ) : (
            <p>{t('No fills match these filters.')}</p>
          )}
        </>
      ) : (
        <p>{t('No executions in this run.')}</p>
      )}
      {rejected.length > 0 && (
        <>
          <Guide
            title={'Rejected orders · ' + rejected.length}
            text="Rejected orders leave cash and positions unchanged."
          />
          {rejected.length > 1 && (
            <p className="reading-note">
              {reasons
                .map(
                  ([reason, count]) =>
                    t(reason.replaceAll('_', ' ')) + ' × ' + count,
                )
                .join(' · ')}
            </p>
          )}
          <div
            className="table-scroll rejected-ledger"
            tabIndex={0}
            role="region"
            aria-label={t('Rejected orders')}
          >
            <table>
              <thead>
                <tr>
                  <th>{t('Signal · UTC')}</th>
                  <th>{t('Side')}</th>
                  <th>{t('Rejected · UTC')}</th>
                  <th>{t('Reason')}</th>
                </tr>
              </thead>
              <tbody>
                {rejected
                  .slice(rejectedStart, rejectedStart + 25)
                  .map((item) => (
                    <tr key={item.rejected_at}>
                      <td>
                        <UtcTime stamp={item.signal.available_at} />
                      </td>
                      <td>{t(item.signal.side)}</td>
                      <td>
                        <UtcTime stamp={item.rejected_at} />
                      </td>
                      <td>{t(item.reason.replaceAll('_', ' '))}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          <Pager
            count={rejected.length}
            size={25}
            start={rejectedStart}
            move={setRejectedStart}
          />
        </>
      )}
      {pending && (
        <p>
          {t('Pending signal ·')} {t(pending.side)} {t('at')}{' '}
          <UtcTime stamp={pending.available_at} />{' '}
          {t('· No eligible open before the run ended.')}{' '}
        </p>
      )}
    </article>
  );
}
