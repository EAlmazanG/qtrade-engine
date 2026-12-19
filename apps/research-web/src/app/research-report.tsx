'use client';

import { TradeChart, tradeFor, barAt } from './trade-chart';
import { useLocale } from './locale';
import { Metric } from './metric';
import { useEffect, useRef, useState, useMemo } from 'react';
import { Guide, Pager } from './visual';
import Link from 'next/link';
import type { Equity, Report } from './research-contract';

function EquityChart({
  points,
  currency,
  initial,
}: {
  points: Equity[];
  currency: string;
  initial: number;
}) {
  const { t } = useLocale();
  const [cursor, setCursor] = useState({ initial, index: initial });
  if (cursor.initial !== initial) setCursor({ initial, index: initial });
  const index = cursor.index;
  function setIndex(next: number) {
    if (next !== index) setCursor({ initial, index: next });
  }
  const point = points[index];
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const area = canvas.current;
    const context = area?.getContext('2d');
    if (!area || !context || points.length === 0) return;
    const values = points.map((point) => Number(point.net_equity));
    if (values.some((value) => !Number.isFinite(value))) return;
    let min = values[0];
    let max = min;
    for (const value of values) {
      min = Math.min(min, value);
      max = Math.max(max, value);
    }
    const draw = () => {
      const width = area.clientWidth;
      const height = area.clientHeight;
      const scale = window.devicePixelRatio || 1;
      area.width = width * scale;
      area.height = height * scale;
      context.scale(scale, scale);
      const pad = 16;
      context.strokeStyle = '#d9e3df';
      for (let i = 0; i < 5; i += 1) {
        const y = pad + (i * (height - 2 * pad)) / 4;
        context.beginPath();
        context.moveTo(pad, y);
        context.lineTo(width - pad, y);
        context.stroke();
      }
      context.beginPath();
      context.strokeStyle = '#007652';
      context.lineWidth = 2;
      values.forEach((value, index) => {
        const x =
          pad + (index * (width - 2 * pad)) / Math.max(1, values.length - 1);
        const y =
          height -
          pad -
          (max === min ? 0.5 : (value - min) / (max - min)) *
            (height - 2 * pad);
        if (index === 0) context.moveTo(x, y);
        else context.lineTo(x, y);
      });
      context.stroke();
    };
    draw();
    const observer = new ResizeObserver(draw);
    observer.observe(area);
    return () => observer.disconnect();
  }, [points]);

  return (
    point && (
      <>
        <output className="readout">
          {point.closed_at} ·{' '}
          <strong>
            {point.net_equity} {currency}
          </strong>{' '}
          {t('· Bar')} {index + 1}
        </output>
        <div className="curve">
          <canvas
            ref={canvas}
            aria-label={t('Net equity at candle closes')}
            role="img"
          />
          <div className="probe">
            <i
              style={{
                left: (index / Math.max(1, points.length - 1)) * 100 + '%',
              }}
            />
            <input
              type="range"
              min={0}
              max={points.length - 1}
              aria-label={t('Inspect equity by bar')}
              aria-valuetext={
                point.closed_at + ' · ' + point.net_equity + ' ' + currency
              }
              value={index}
              onChange={(event) => setIndex(Number(event.target.value))}
              onPointerMove={(event) => {
                if (event.pointerType !== 'mouse') return;
                const rect = event.currentTarget.getBoundingClientRect();
                setIndex(
                  Math.round(
                    Math.min(
                      1,
                      Math.max(0, (event.clientX - rect.left) / rect.width),
                    ) *
                      (points.length - 1),
                  ),
                );
              }}
            />
          </div>
        </div>
      </>
    )
  );
}

const decimal = new Intl.NumberFormat('en', { maximumFractionDigits: 8 });
const percentage = new Intl.NumberFormat('en', {
  style: 'percent',
  maximumFractionDigits: 4,
});

function display(value: string, formatter = decimal): string {
  const numeric = Number(value);
  return Number.isFinite(numeric) ? formatter.format(numeric) : value;
}

export function ResearchReport({ report }: { report: Report }) {
  const { t } = useLocale();
  const { result } = report;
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
  const assessed = result.fills.some(
    (fill) => fill.sell_assessments !== undefined,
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
      <p className="run-id">
        <strong>{report.manifest.instrument}</strong>{' '}
        {report.manifest.strategy && (
          <span>
            {t(report.manifest.strategy)} {report.manifest.settings}
          </span>
        )}
        <code>{report.run_id}</code>
      </p>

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
            {t('Filled orders')} {result.fills.length} · {t('Rejected orders')}{' '}
            {rejected.length} · {t('Pending orders')} {pending ? 1 : 0}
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
                          {t(fill.signal.side)} {fill.quantity}{' '}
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
                          key={trade.entry.filled_at}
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
                          <dd>{fill.signal.available_at}</dd>
                        </div>
                        <div>
                          <dt>
                            <Metric name="Filled · UTC" />
                          </dt>
                          <dd>{fill.filled_at}</dd>
                        </div>
                        <div>
                          <dt>
                            <Metric
                              term="Reference → fill"
                              name={`Reference → fill · ${currency}`}
                            />
                          </dt>
                          <dd>
                            {fill.reference_price} → {fill.price}
                          </dd>
                        </div>
                        <div>
                          <dt>
                            <Metric
                              term="Commission"
                              name={`Commission · ${currency}`}
                            />
                          </dt>
                          <dd>{fill.commission}</dd>
                        </div>
                        {fill.sell_assessments !== undefined && (
                          <div>
                            <dt>
                              <Metric
                                term="Sell assessments"
                                name={`Sell assessments · ${currency}`}
                              />
                            </dt>
                            <dd>{fill.sell_assessments}</dd>
                          </div>
                        )}
                        <div>
                          <dt>
                            <Metric
                              term="Cash after"
                              name={`Cash after · ${currency}`}
                            />
                          </dt>
                          <dd>{fill.cash_after}</dd>
                        </div>
                        <div>
                          <dt>
                            <Metric name="Position after · units" />
                          </dt>
                          <dd>{fill.quantity_after ?? '—'}</dd>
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
                        <td>{fill.quantity}</td>
                        <td>{fill.price}</td>
                        <td>{fill.commission}</td>
                        {assessed && <td>{fill.sell_assessments ?? '—'}</td>}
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
          <div className="table-scroll">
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
                      <td>{item.signal.available_at}</td>
                      <td>{t(item.signal.side)}</td>
                      <td>{item.rejected_at}</td>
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
          {pending.available_at}{' '}
          {t('· No eligible open before the run ended.')}{' '}
        </p>
      )}
    </article>
  );
}
