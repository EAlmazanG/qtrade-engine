import type { ExperimentReport } from './contract';
import { FoldUncertainty } from './fold-diagnostic';

const percentage = new Intl.NumberFormat('en', {
  style: 'percent',
  maximumFractionDigits: 4,
});
function percent(value?: string | null) {
  return value == null ? '—' : percentage.format(Number(value));
}

export function ExperimentResults({ report }: { report: ExperimentReport }) {
  const id = report.experiment_id;
  const label =
    report.proposed_periods !== undefined ? 'Fast / slow' : 'Threshold';
  const displayPeriod = (
    periods?: { fast_period: number; slow_period: number } | null,
  ) => (periods ? `${periods.fast_period} / ${periods.slow_period}` : null);
  return (
    <article className="report">
      <div className="section-heading">
        <h2>Experiment report</h2>
        <a
          href={`/api/research/experiments/${id}/report`}
          download={`${id}.json`}
        >
          Download JSON
        </a>
      </div>
      <p className="run-id">
        <code>{id}</code>
      </p>
      <dl className="metrics">
        <div>
          <dt>Strategy net return</dt>
          <dd>{percent(report.compounded_net_return)}</dd>
        </div>
        <div>
          <dt>Buy and hold</dt>
          <dd>{percent(report.compounded_benchmark_return)}</dd>
        </div>
        <div>
          <dt>
            {label === 'Threshold' ? 'Proposed threshold' : 'Proposed periods'}
          </dt>
          <dd>
            {displayPeriod(report.proposed_periods) ??
              report.proposed_threshold ??
              'No candidate'}
          </dd>
        </div>
      </dl>
      <FoldUncertainty
        key={id}
        experimentId={id}
        scenarios={report.scenarios}
      />
      <h3>Validation by window and cost scenario</h3>
      <div
        className="table-scroll"
        role="region"
        aria-label="Validation comparison"
        tabIndex={0}
      >
        <table>
          <thead>
            <tr>
              {[
                'Window',
                label,
                'Costs',
                'Strategy',
                'Buy and hold',
                'Drawdown',
                'Exposure',
                'Turnover',
                'Fees and friction',
                'Fills',
              ].map((label) => (
                <th key={label} scope="col">
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {report.folds.flatMap((fold, index) =>
              fold.validation.length ? (
                fold.validation.map(({ scenario, strategy, benchmark }) => (
                  <tr key={`${index}-${scenario}`}>
                    <td>
                      {index + 1} · bars {fold.window.validation.start}–
                      {fold.window.validation.stop - 1}
                    </td>
                    <td>
                      {displayPeriod(fold.selected_periods) ?? fold.selected}
                    </td>
                    <td>{scenario}</td>
                    <td>
                      {strategy.metrics
                        ? percent(strategy.metrics.net_return)
                        : strategy.status}
                    </td>
                    <td>
                      {benchmark.status === 'completed' && benchmark.metrics
                        ? percent(benchmark.metrics.net_return)
                        : benchmark.status}
                    </td>
                    <td>{percent(strategy.metrics?.max_drawdown)}</td>
                    <td>{percent(strategy.metrics?.exposure)}</td>
                    <td>{percent(strategy.metrics?.turnover)}</td>
                    <td>
                      {strategy.metrics
                        ? Number(strategy.metrics.total_cost).toFixed(2) +
                          ' ' +
                          report.currency
                        : '—'}
                    </td>
                    <td>{strategy.metrics?.fills ?? '—'}</td>
                  </tr>
                ))
              ) : (
                <tr key={index}>
                  <td>{index + 1}</td>
                  <td colSpan={9}>No candidate qualified in training.</td>
                </tr>
              ),
            )}
          </tbody>
        </table>
      </div>
      <h3>Training trials</h3>
      <div
        className="table-scroll"
        role="region"
        aria-label="Training trials"
        tabIndex={0}
      >
        <table>
          <thead>
            <tr>
              {['Window', label, 'Status', 'Net return', 'Reason'].map(
                (label) => (
                  <th key={label} scope="col">
                    {label}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody>
            {report.folds.flatMap((fold, index) =>
              fold.trials.map((trial) => (
                <tr key={`${index}-${trial.id}`}>
                  <td>{index + 1}</td>
                  <td>{displayPeriod(trial.periods) ?? trial.threshold}</td>
                  <td>{trial.status}</td>
                  <td>{percent(trial.metrics?.net_return)}</td>
                  <td>{trial.reason ?? '—'}</td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>
    </article>
  );
}
