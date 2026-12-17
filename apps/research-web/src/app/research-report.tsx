'use client';

import { useEffect, useRef } from 'react';
import Link from 'next/link';
import type { Equity, Report } from './research-contract';

function EquityChart({ points }: { points: Equity[] }) {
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
      context.strokeStyle = '#2d4944';
      for (let i = 0; i < 5; i += 1) {
        const y = pad + (i * (height - 2 * pad)) / 4;
        context.beginPath();
        context.moveTo(pad, y);
        context.lineTo(width - pad, y);
        context.stroke();
      }
      context.beginPath();
      context.strokeStyle = '#b9f580';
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
    <canvas ref={canvas} aria-label="Net equity at candle closes" role="img" />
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
  const { result } = report;
  const { currency } = report.manifest;
  const assessed = result.fills.some(
    (fill) => fill.sell_assessments !== undefined,
  );
  return (
    <article className="report">
      <div className="section-heading">
        <h2>Run report</h2>
        <div className="report-actions">
          <Link href={`/compare?left=${report.run_id}`}>Compare run</Link>
          <a
            href={`/api/research/runs/${report.run_id}/report`}
            download={`${report.run_id}.json`}
          >
            Download JSON
          </a>
        </div>
      </div>
      <p className="run-id">
        <strong>{report.manifest.instrument}</strong>{' '}
        <code>{report.run_id}</code>
      </p>
      <dl className="metrics">
        <div>
          <dt>Net return</dt>
          <dd>{display(result.net_return, percentage)}</dd>
        </div>
        <div>
          <dt>Max drawdown</dt>
          <dd>{display(result.max_drawdown, percentage)}</dd>
        </div>
        <div>
          <dt>Gross P&amp;L</dt>
          <dd>
            {display(result.gross_pnl)} {currency}
          </dd>
        </div>
        <div>
          <dt>Net P&amp;L</dt>
          <dd>
            {display(result.net_pnl)} {currency}
          </dd>
        </div>
        <div>
          <dt>Total costs</dt>
          <dd>
            {display(result.total_cost)} {currency}
          </dd>
        </div>
      </dl>
      <h3>Net equity</h3>
      <EquityChart points={result.equity_curve} />
      <p className="series-limits">
        <span>{result.equity_curve[0]?.closed_at}</span>
        <span>{result.equity_curve.at(-1)?.closed_at}</span>
      </p>
      <h3>
        Executions <small>{result.fills.length}</small>
      </h3>
      {result.fills.length ? (
        <div
          className="table-scroll"
          tabIndex={0}
          aria-label="Execution ledger"
          role="region"
        >
          <table>
            <thead>
              <tr>
                {[
                  'Filled at (UTC)',
                  'Signal at (UTC)',
                  'Side',
                  'Quantity',
                  `Reference (${currency})`,
                  `Fill (${currency})`,
                  `Commission (${currency})`,
                  ...(assessed ? [`Sell assessments (${currency})`] : []),
                  `Cash after (${currency})`,
                ].map((label) => (
                  <th key={label} scope="col">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {result.fills.map((fill) => (
                <tr key={fill.filled_at}>
                  <td>{fill.filled_at}</td>
                  <td>{fill.signal.available_at}</td>
                  <td>{fill.signal.side}</td>
                  <td>{fill.quantity}</td>
                  <td>{fill.reference_price}</td>
                  <td>{fill.price}</td>
                  <td>{fill.commission}</td>
                  {assessed && <td>{fill.sell_assessments ?? '—'}</td>}
                  <td>{fill.cash_after}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>No executions in this run.</p>
      )}
    </article>
  );
}
