'use client';

import { useEffect, useRef, useState } from 'react';

import { request } from '../research-contract';
import { type FoldDiagnostic, readFoldDiagnostic } from './contract';

const points = new Intl.NumberFormat('en', { maximumFractionDigits: 2 });
const display = (value: string) => points.format(Number(value) * 100) + ' pp';

export function FoldUncertainty({
  experimentId,
  scenarios,
}: {
  experimentId: string;
  scenarios: string[];
}) {
  const [scenario, setScenario] = useState('base');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [diagnostic, setDiagnostic] = useState<FoldDiagnostic>();
  const pending = useRef<AbortController | null>(null);

  useEffect(() => () => pending.current?.abort(), []);

  async function estimate() {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setError('');
    try {
      const query = new URLSearchParams({ scenario });
      const response = await request(
        'experiments/' + experimentId + '/report/uncertainty?' + query,
        { signal: controller.signal },
      );
      if (!controller.signal.aborted) {
        setDiagnostic(readFoldDiagnostic(response, experimentId, scenario));
      }
    } catch (cause) {
      if (!controller.signal.aborted) {
        setError(cause instanceof Error ? cause.message : 'Diagnostic failed');
      }
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <section aria-label="Return uncertainty">
      <h3>Return uncertainty</h3>
      <div className="diagnostic-controls">
        <label>
          Cost scenario
          <select
            disabled={busy}
            value={scenario}
            onChange={(event) => {
              setScenario(event.target.value);
              setDiagnostic(undefined);
              setError('');
            }}
          >
            {scenarios.map((name) => (
              <option key={name} value={name}>
                {name === 'base' ? 'Base costs' : name.replaceAll('_', ' ')}
              </option>
            ))}
          </select>
        </label>
        <button type="button" disabled={busy} onClick={() => void estimate()}>
          Estimate uncertainty
        </button>
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <div role="status">
        {busy && 'Estimating return uncertainty…'}
        {diagnostic && (
          <p>
            {diagnostic.paired_fold_count} of {diagnostic.fold_count} paired
            folds
            {diagnostic.mean_net_excess_return !== null && (
              <>
                {' '}
                · Mean net excess return{' '}
                {display(diagnostic.mean_net_excess_return)}
              </>
            )}
          </p>
        )}
      </div>
      {diagnostic?.interval_unavailable_reason ===
        'incomplete_paired_folds' && (
        <p>
          Every validation fold needs completed strategy and benchmark results.
        </p>
      )}
      {diagnostic?.interval_unavailable_reason === 'insufficient_folds' && (
        <p>At least 12 paired validation folds are needed for an interval.</p>
      )}
      {!!diagnostic?.intervals.length && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Folds per block</th>
                <th scope="col">95% lower bound</th>
                <th scope="col">95% upper bound</th>
              </tr>
            </thead>
            <tbody>
              {diagnostic.intervals.map(
                ({ block_length, lower_95, upper_95 }) => (
                  <tr key={block_length}>
                    <th scope="row">{block_length}</th>
                    <td>{display(lower_95)}</td>
                    <td>{display(upper_95)}</td>
                  </tr>
                ),
              )}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
