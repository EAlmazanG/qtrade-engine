'use client';

import { useLocale } from '../locale';
import { Hint } from '../parameter';
import { Metric } from '../metric';
import { useEffect, useRef, useState } from 'react';

import { request } from '../research-contract';
import { type FoldDiagnostic, readFoldDiagnostic } from './contract';

export function FoldUncertainty({
  experimentId,
  scenarios,
  scenarioLabel,
}: {
  experimentId: string;
  scenarios: string[];
  scenarioLabel: (name: string) => string;
}) {
  const { t, language } = useLocale();
  const points = new Intl.NumberFormat(language, { maximumFractionDigits: 2 });
  const display = (value: string) => points.format(Number(value) * 100) + ' pp';

  const [scenario, setScenario] = useState('base');
  const [searches, setSearches] = useState('1');
  const valid =
    Number.isInteger(Number(searches)) &&
    Number(searches) >= 1 &&
    Number(searches) <= 1000000;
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
      if (Number(searches) > 1) query.set('searches', String(Number(searches)));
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
    <section aria-label={t('Return uncertainty')}>
      <h3>{t('How reliable is the advantage?')}</h3>
      <p>
        {t(
          'Across all windows, compare the average return gap with zero. If the 95% interval includes zero, the direction is uncertain.',
        )}
      </p>

      <div className="diagnostic-controls">
        <label>
          {t('Cost scenario')}{' '}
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
                {name === 'base' ? t('Base costs') : scenarioLabel(name)}
              </option>
            ))}
          </select>
        </label>
        <div>
          <label>
            {t('Studies compared')}{' '}
            <input
              style={{ width: '8ch' }}
              type="number"
              min={1}
              max={1000000}
              step={1}
              value={searches}
              disabled={busy}
              onChange={(event) => {
                setSearches(event.target.value);
                setDiagnostic(undefined);
                setError('');
              }}
            />
          </label>
          <Hint
            label="Studies compared"
            text="Include discarded studies on the same data. The correction also counts each cost scenario."
          />
        </div>
        <button
          type="button"
          disabled={busy || !valid}
          onClick={() => void estimate()}
        >
          {t('Estimate uncertainty')}{' '}
        </button>
      </div>
      {error && (
        <p role="alert" className="error">
          {t(error)}
        </p>
      )}
      <div role="status">
        {busy && t('Estimating return uncertainty…')}
        {diagnostic && (
          <p>
            {diagnostic.paired_fold_count} {t('of')} {diagnostic.fold_count}{' '}
            {t('paired folds')}{' '}
            {diagnostic.mean_net_excess_return !== null && (
              <>
                {' '}
                {t('· Mean net excess return')}{' '}
                {display(diagnostic.mean_net_excess_return)}
              </>
            )}
          </p>
        )}
      </div>
      {diagnostic?.interval_unavailable_reason ===
        'incomplete_paired_folds' && (
        <p>
          {t(
            'Every validation fold needs completed strategy and benchmark results.',
          )}{' '}
        </p>
      )}
      {diagnostic?.interval_unavailable_reason === 'insufficient_folds' && (
        <p>
          {t('At least 12 paired validation folds are needed for an interval.')}
        </p>
      )}
      {diagnostic?.selection && (
        <div className="selection-check">
          <strong>
            {t(
              diagnostic.selection.robust
                ? 'Sensitivity checks passed'
                : 'Sensitivity checks failed',
            )}
          </strong>
          <span>
            {t('Adjusted p-value')} ·{' '}
            {Number(diagnostic.selection.adjusted_p_value).toPrecision(3)}{' '}
            <small>
              ({diagnostic.family_size} {t('comparisons')})
            </small>
          </span>
          <span>
            {t('Mean without the best window')} ·{' '}
            {display(diagnostic.selection.mean_without_best_fold)}
          </span>
          <Hint
            label="Sensitivity checks"
            text="Requires adjusted p ≤ 0.05, two positive lower bounds and positive mean excess without the best window. Independent testing is still required."
          />
        </div>
      )}
      {diagnostic?.selection === null && diagnostic.intervals.length > 0 && (
        <p>{t('Identical excess returns prevent a variability check.')}</p>
      )}
      {!!diagnostic?.intervals.length && (
        <div
          className="table-scroll"
          role="region"
          tabIndex={0}
          aria-label={t('Sensitivity checks')}
        >
          <table>
            <thead>
              <tr>
                <th scope="col" aria-label={t('Folds per block')}>
                  <Metric name="Folds per block" />
                </th>
                <th scope="col" aria-label={t('95% lower bound')}>
                  <Metric name="95% lower bound" />
                </th>
                <th scope="col" aria-label={t('95% upper bound')}>
                  <Metric name="95% upper bound" />
                </th>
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
