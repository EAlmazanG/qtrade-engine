import { FeeOrigins } from '../fee-origins';
import { useRouter } from 'next/navigation';
import { request, run } from '../research-contract';
import { marketLabel } from '../market-name';
import {
  formatDecision,
  trainingDecision,
  validationReason,
  conclusion,
  verdict,
} from './decisions';
import { useLocale } from '../locale';
import { Metric, ExperimentGlossary } from '../metric';
import { useState } from 'react';
import { Bar, Pager } from '../visual';
import type { ExperimentReport, Trial } from './contract';
import { WindowExits } from './window-exits';
import { FoldUncertainty } from './fold-diagnostic';

function stamp(value: string) {
  return value.slice(0, 16).replace('T', ' ');
}
function FixedReplay({ id }: { id: string }) {
  const { t } = useLocale();
  const router = useRouter();
  const [status, setStatus] = useState<'idle' | 'pending' | 'failed'>('idle');
  async function replay() {
    setStatus('pending');
    try {
      const job = run(
        await request('experiments/' + id + '/replay', { method: 'POST' }),
      );
      router.push('/?run=' + encodeURIComponent(job.id));
    } catch {
      setStatus('failed');
    }
  }
  return (
    <div className="section-heading">
      <p className="reading-note">
        {t('Same development data. Independent evaluation is still required.')}
      </p>
      <button type="button" disabled={status === 'pending'} onClick={replay}>
        {t('Backtest fixed parameters')}
      </button>
      {status === 'failed' && <span role="alert">{t('Backtest failed')}</span>}
    </div>
  );
}

export function ExperimentResults({ report }: { report: ExperimentReport }) {
  const { t, language } = useLocale();
  const percentage = new Intl.NumberFormat(language, {
    style: 'percent',
    maximumFractionDigits: 4,
  });
  const percent = (value?: string | null) =>
    value == null ? '—' : percentage.format(Number(value));
  function extraMetrics(metrics: Trial['metrics'], benchmark?: Trial) {
    if (allMetrics || !metrics) return null;
    return (
      <details className="row-metrics">
        <summary>{t('Row metrics')}</summary>
        <small>
          {t('Net return')} · {percent(metrics.net_return)}
        </small>
        {benchmark && (
          <small>
            {t('Buy and hold')} ·{' '}
            {benchmark.status === 'completed' && benchmark.metrics
              ? percent(benchmark.metrics.net_return)
              : t(benchmark.status)}
          </small>
        )}
        <small>
          {t('Fills')} · {metrics.fills}
        </small>
        <small>
          {t('Drawdown')} · {percent(metrics.max_drawdown)}
        </small>
        {benchmark && (
          <>
            <small>
              {t('Exposure')} · {percent(metrics.exposure)}
            </small>
            <small>
              {t('Turnover')} · {percent(metrics.turnover)}
            </small>
            <small>
              {t('Fees and friction')} · {fees(metrics)}
            </small>
          </>
        )}
      </details>
    );
  }
  function fees(metrics: NonNullable<Trial['metrics']>) {
    return (
      Number(metrics.total_cost).toLocaleString(language, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 8,
      }) +
      ' ' +
      report.currency
    );
  }
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<number>(0);
  const [trialOffset, setTrialOffset] = useState(0);
  const [allMetrics, showMetrics] = useState(false);
  const [scenario, setScenario] = useState(report.scenarios[0]);
  const windows = report.folds.slice(offset, offset + 8).map((fold, i) => ({
    fold,
    index: i + offset,
    pair: fold.validation.find((entry) => entry.scenario === scenario),
  }));
  const visible = windows.filter(
    ({ index }) => selected === -1 || index === selected,
  );
  const trials = visible.flatMap(({ fold, index }) =>
    fold.trials.map((trial) => ({ trial, index })),
  );
  const trialLimit = trials.reduce(
    (max, { trial }) =>
      Math.max(max, Math.abs(Number(trial.metrics?.net_return ?? 0))),
    0,
  );
  const limit = Math.max(
    ...windows.flatMap(({ pair }) =>
      [pair?.strategy, pair?.benchmark].map((t) =>
        Math.abs(Number(t?.metrics?.net_return ?? 0)),
      ),
    ),
  );
  function focusWindow(index: number) {
    setSelected(index);
    setTrialOffset(0);
  }
  const current = selected === -1 ? undefined : report.folds[selected];
  const skipped =
    report.folds.length > 0 &&
    report.folds.every((fold) => !fold.validation.length);
  const scenarioLabel = (name: string) => {
    const shock = report.shocks?.[name];
    if (shock)
      return (
        t(shock.component === 'spread' ? 'Spread' : 'Slippage per side') +
        ' +' +
        shock.bps +
        ' ' +
        t('bps')
      );
    return name.startsWith('stress_') && report.multipliers?.[name]
      ? t('Costs') + ' × ' + report.multipliers[name]
      : name === 'base'
        ? t('Base costs')
        : t(name);
  };
  const outcome = verdict(report);
  const summary = conclusion(report, t, scenarioLabel);
  const review = (issues: Parameters<typeof validationReason>[0]) =>
    formatDecision(
      validationReason(issues, Boolean(report.rules?.aggregate), t),
      language,
    );
  const failures =
    report.decision?.windows.flatMap(({ window, validation }) =>
      report.scenarios
        .filter((name) => validation[name]?.length)
        .map((name) => ({ index: window - 1, name, issues: validation[name] })),
    ) ?? [];
  const selectedFailure = failures.findIndex(
    (f) => f.index === selected && f.name === scenario,
  );
  const failure = failures[selectedFailure];
  const id = report.experiment_id;
  const label =
    report.proposed_periods !== undefined ? 'Fast / slow' : 'Threshold';
  const displayPeriod = (
    periods?: { fast_period: number; slow_period: number } | null,
  ) => (periods ? `${periods.fast_period} / ${periods.slow_period}` : null);
  const proposal =
    displayPeriod(report.proposed_periods) ?? report.proposed_threshold;
  const winners = report.folds.map(
    (fold) => displayPeriod(fold.selected_periods) ?? fold.selected,
  );
  const matching = winners.filter((value) => value === proposal).length;
  return (
    <article className="report experiment-report">
      <div className="section-heading">
        <h2>{t('Experiment report')}</h2>
        <a
          href={`/api/research/experiments/${id}/report`}
          download={`${id}.json`}
        >
          {t('Download JSON')}{' '}
        </a>
      </div>
      <p className="run-id">
        <strong>{marketLabel(report.instrument)}</strong>
        <code title={id}>{id.slice(0, 10)}</code>
      </p>
      <section
        aria-label={t('Validation outcome')}
        className="decision-panel"
        data-qualified={outcome === 'Candidate for independent validation'}
      >
        <strong className="outcome">{t(outcome)}</strong>
        {summary && (
          <div className="report-verdict">
            {summary.split('\n').map((line, i) => (
              <div key={i} title={line}>
                {formatDecision(line, language)}
              </div>
            ))}
          </div>
        )}
      </section>
      <dl className="metrics">
        <div>
          <dt>
            <Metric name="Walk-forward return" />
          </dt>
          <dd>{percent(report.compounded_net_return)}</dd>
        </div>
        <div>
          <dt>
            <Metric name="Buy and hold" />
          </dt>
          <dd>{percent(report.compounded_benchmark_return)}</dd>
        </div>
        <div>
          <dt>
            <Metric
              name={
                label === 'Threshold'
                  ? 'Proposed threshold'
                  : 'Proposed periods'
              }
            />
          </dt>
          <dd>
            {displayPeriod(report.proposed_periods) ??
              report.proposed_threshold ??
              t('No candidate')}
          </dd>
        </div>
      </dl>
      <FeeOrigins key={'fees-' + id} kind="experiments" id={id} />
      <p className="reading-note">
        {t(
          'Each validation window starts flat with fresh capital. Totals compound window returns at base costs.',
        )}
      </p>
      {Object.entries(report.decision?.duplicate_scenarios ?? {}).map(
        ([name, same]) => (
          <p key={name} className="reading-note">
            {t('Equivalent costs')} · {scenarioLabel(name)} ={' '}
            {scenarioLabel(same)}
          </p>
        ),
      )}

      <p className="reading-note">
        {t('Distinct training winners')} ·{' '}
        {new Set(winners.filter(Boolean)).size}
        {proposal && (
          <>
            {' '}
            · {t('Last winner selected in')} {matching} / {winners.length}{' '}
            {t('windows')}
          </>
        )}
      </p>
      {proposal && <FixedReplay key={id} id={id} />}
      <ExperimentGlossary moving={label === 'Fast / slow'} />
      {windows.length > 0 && (
        <section className="report-step">
          <h3>{t('How results vary over time')}</h3>
          <p>
            {t(
              'Each window uses earlier bars to choose settings and later bars to test them. Select a row to follow both steps.',
            )}
          </p>
          <div className="page-controls">
            {!skipped && (
              <label>
                {t('Chart costs')}{' '}
                <select
                  value={scenario}
                  onChange={(event) => setScenario(event.target.value)}
                >
                  {report.scenarios.map((name) => (
                    <option key={name} value={name}>
                      {scenarioLabel(name)}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <button
              type="button"
              aria-pressed={selected === -1}
              onClick={() => focusWindow(selected === -1 ? offset : -1)}
            >
              {selected === -1
                ? t('View one window')
                : t('Compare windows')}{' '}
            </button>
          </div>
          {failures.length > 0 && (
            <div className="validation-review">
              <label>
                {t('Review failed checks')}
                <select
                  value={selectedFailure}
                  onChange={(event) => {
                    const entry = failures[Number(event.target.value)];
                    if (!entry) return;
                    setOffset(Math.floor(entry.index / 8) * 8);
                    focusWindow(entry.index);
                    setScenario(entry.name);
                  }}
                >
                  <option disabled value={-1}>
                    {t('Choose a window')}
                  </option>
                  {failures.map((entry, i) => (
                    <option key={i} value={i}>
                      {t('Window')} {entry.index + 1} ·{' '}
                      {scenarioLabel(entry.name)}
                    </option>
                  ))}
                </select>
              </label>
              {failure && (
                <span role="status" aria-label={t('Reason')}>
                  {review(failure.issues)}
                </span>
              )}
            </div>
          )}
          <div className="window-row">
            <span>{t('Validation dates · UTC')}</span>
            <span>{t('Strategy return')}</span>
            <span>{t('Buy & hold')}</span>
          </div>
          {windows.map(({ fold, index, pair }) => (
            <button
              type="button"
              className="window-row"
              key={index}
              aria-pressed={selected === index}
              onClick={() => focusWindow(index)}
            >
              <span>
                {index + 1} · {stamp(fold.validation_opened_at)}{' '}
                <small>
                  {t('to')} {stamp(fold.validation_closed_at)}
                </small>
              </span>
              {pair ? (
                [pair.strategy, pair.benchmark].map((trial, i) => (
                  <span key={i}>
                    {trial.metrics &&
                    (i === 0 || trial.status === 'completed') ? (
                      <>
                        <Bar
                          value={Number(trial.metrics.net_return)}
                          limit={limit}
                        />
                        {percent(trial.metrics.net_return)}
                      </>
                    ) : (
                      '—'
                    )}
                  </span>
                ))
              ) : (
                <span className="unscored">
                  {
                    fold.trials.filter((trial) => trial.status === 'rejected')
                      .length
                  }{' '}
                  {t('of')} {fold.trials.length}{' '}
                  {t('trials rejected · No validation')}{' '}
                </span>
              )}
            </button>
          ))}
          <Pager
            count={report.folds.length}
            start={offset}
            size={8}
            move={(n) => {
              setOffset(n);
              focusWindow(n);
            }}
          />
        </section>
      )}
      {windows.length > 0 && (
        <>
          <div className="window-caption">
            {current
              ? t('Window') + ' ' + (selected + 1) + ' / ' + report.folds.length
              : t('Windows on this page')}
          </div>
          <section className="report-step">
            <h3>{t('1 · Training — which settings were chosen?')}</h3>
            {current?.training_opened_at &&
              current.training_closed_at &&
              current.window.training && (
                <div className="sample-range">
                  {stamp(current.training_opened_at)} →{' '}
                  {stamp(current.training_closed_at)} UTC ·{' '}
                  {current.window.training.stop - current.window.training.start}{' '}
                  {t('bars')}
                </div>
              )}
            <p>
              {t(
                'One row per configuration. The best eligible return advances, even if it is negative.',
              )}
            </p>
            {report.rules && (
              <small className="criteria">
                {t('Fills')} ≥ {report.rules.minimum_fills} · {t('Drawdown')} ≤{' '}
                {percent(report.rules.maximum_drawdown)} ·{' '}
                {t('Rejected orders')} = 0
              </small>
            )}

            <label className="metric-switch">
              <input
                type="checkbox"
                checked={allMetrics}
                onChange={(event) => showMetrics(event.target.checked)}
              />
              {t('Full tables')}
            </label>
            <div
              className={
                allMetrics
                  ? 'table-scroll'
                  : 'table-scroll key-metrics training'
              }
              role="region"
              aria-label={t('Training trials')}
              tabIndex={0}
            >
              <table>
                <thead>
                  <tr>
                    {[
                      ...(current ? [] : ['Window']),
                      label,
                      'Status',
                      'Net return',
                      'Fills',
                      'Drawdown',
                    ].map((label) => (
                      <th key={label} scope="col" aria-label={t(label)}>
                        <Metric name={label} />
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {trials
                    .slice(trialOffset, trialOffset + 25)
                    .map(({ trial, index }) => {
                      const [status, reason] = trainingDecision(
                        trial,
                        report.folds[index],
                        report.decision?.windows[index],
                        t,
                      );
                      return (
                        <tr
                          className={
                            status === t('Selected') ? 'selected-row' : ''
                          }
                          key={`${index}-${trial.id}`}
                        >
                          {!current && <td>{index + 1}</td>}
                          <td>
                            {displayPeriod(trial.periods) ?? trial.threshold}
                          </td>
                          <td className="decision">
                            <strong>{status}</strong>
                            <small>{formatDecision(reason, language)}</small>
                            {extraMetrics(trial.metrics)}
                          </td>
                          <td>
                            {percent(trial.metrics?.net_return)}
                            {trial.metrics && (
                              <Bar
                                value={Number(trial.metrics.net_return)}
                                limit={trialLimit}
                              />
                            )}
                          </td>
                          <td>{trial.metrics?.fills ?? '—'}</td>
                          <td>{percent(trial.metrics?.max_drawdown)}</td>
                        </tr>
                      );
                    })}
                </tbody>
              </table>
            </div>
            <Pager
              count={trials.length}
              start={trialOffset}
              size={25}
              move={setTrialOffset}
            />
          </section>{' '}
          <section className="report-step">
            <h3>
              {t('2 · Validation — did those settings work on later bars?')}
            </h3>
            {current && (
              <div className="sample-range">
                {stamp(current.validation_opened_at)} →{' '}
                {stamp(current.validation_closed_at)} UTC ·{' '}
                {current.window.validation.stop -
                  current.window.validation.start}{' '}
                {t('bars')}
              </div>
            )}
            {current && !current.validation.length ? (
              <p>{t('No candidate passed training. Validation skipped.')}</p>
            ) : (
              <>
                <p>
                  {current && (
                    <strong>
                      {t(label)} ·{' '}
                      {displayPeriod(current.selected_periods) ??
                        current.selected}
                      .{' '}
                    </strong>
                  )}
                  {t(
                    'Each row replays the selection on the same later bars with different trading costs.',
                  )}
                </p>
                <div
                  className={
                    allMetrics
                      ? 'table-scroll'
                      : 'table-scroll key-metrics validation'
                  }
                  role="region"
                  aria-label={t('Validation comparison')}
                  tabIndex={0}
                >
                  <table>
                    <thead>
                      <tr>
                        {[
                          ...(current ? [] : ['Window', label]),
                          'Costs',
                          'Validation',
                          'Strategy',
                          'Buy and hold',
                          'Drawdown',
                          'Exposure',
                          'Turnover',
                          'Fees and friction',
                          'Fills',
                        ].map((label) => (
                          <th key={label} scope="col" aria-label={t(label)}>
                            <Metric name={label} />
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {visible.flatMap(({ fold, index }) =>
                        fold.validation.length ? (
                          fold.validation.map(
                            ({ scenario, strategy, benchmark }) => (
                              <tr
                                className={
                                  index === failure?.index &&
                                  scenario === failure.name
                                    ? 'selected-row'
                                    : undefined
                                }
                                key={`${index}-${scenario}`}
                              >
                                {!current && (
                                  <>
                                    <td>
                                      {index + 1} {t('· bars')}{' '}
                                      {fold.window.validation.start}–
                                      {fold.window.validation.stop - 1}
                                    </td>
                                    <td>
                                      {displayPeriod(fold.selected_periods) ??
                                        fold.selected}
                                    </td>
                                  </>
                                )}
                                <td>{scenarioLabel(scenario)}</td>
                                <td className="decision">
                                  {review(
                                    report.decision?.windows[index]?.validation[
                                      scenario
                                    ],
                                  )}
                                  {extraMetrics(strategy.metrics, benchmark)}
                                </td>
                                <td>
                                  {strategy.metrics
                                    ? percent(strategy.metrics.net_return)
                                    : t(strategy.status)}
                                </td>
                                <td>
                                  {benchmark.status === 'completed' &&
                                  benchmark.metrics
                                    ? percent(benchmark.metrics.net_return)
                                    : t(benchmark.status)}
                                </td>
                                <td>
                                  {percent(strategy.metrics?.max_drawdown)}
                                </td>
                                <td>{percent(strategy.metrics?.exposure)}</td>
                                <td>{percent(strategy.metrics?.turnover)}</td>
                                <td>
                                  {strategy.metrics
                                    ? fees(strategy.metrics)
                                    : '—'}
                                </td>
                                <td>{strategy.metrics?.fills ?? '—'}</td>
                              </tr>
                            ),
                          )
                        ) : (
                          <tr key={index}>
                            {!current && <td>{index + 1}</td>}
                            <td colSpan={10}>
                              {t('No candidate qualified in training.')}
                            </td>
                          </tr>
                        ),
                      )}
                    </tbody>
                  </table>
                </div>
                <WindowExits
                  windows={visible}
                  currency={report.currency}
                  scenarioLabel={scenarioLabel}
                />
              </>
            )}
          </section>
        </>
      )}
      {!skipped && (
        <div className="report-step">
          <FoldUncertainty
            key={id}
            experimentId={id}
            scenarios={report.scenarios}
            scenarioLabel={scenarioLabel}
          />
        </div>
      )}
    </article>
  );
}
