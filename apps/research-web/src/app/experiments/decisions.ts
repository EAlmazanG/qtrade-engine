import type { ExperimentReport, Fold, Rules, Trial } from './contract';

type Translate = (value: string) => string;
function violations(
  trial: Trial,
  rules: Rules,
  t: Translate,
  validation: boolean,
) {
  const m = trial.metrics;
  if (!m) return [t(trial.reason ?? trial.status)];
  const reasons: string[] = [];
  if ((!validation || !rules.aggregate) && m.fills < rules.minimum_fills)
    reasons.push(t('Fills') + ' ' + m.fills + ' < ' + rules.minimum_fills);
  if (Number(m.max_drawdown) > Number(rules.maximum_drawdown))
    reasons.push(
      t('Drawdown') +
        ' ' +
        Number((Number(m.max_drawdown) * 100).toFixed(6)) +
        '% > ' +
        Number((Number(rules.maximum_drawdown) * 100).toFixed(6)) +
        '%',
    );
  if (m.rejected_orders)
    reasons.push(t('Rejected orders') + ' · ' + m.rejected_orders);
  if (validation && !rules.aggregate && Number(m.net_return) <= 0)
    reasons.push(t('Net return must be positive'));
  return reasons;
}

function isSelected(trial: Trial, fold: Fold) {
  if (trial.periods)
    return (
      trial.periods.fast_period === fold.selected_periods?.fast_period &&
      trial.periods.slow_period === fold.selected_periods?.slow_period
    );
  return trial.threshold !== null && trial.threshold === fold.selected;
}

export function trainingDecision(
  trial: Trial,
  fold: Fold,
  rules: Rules | undefined,
  t: Translate,
) {
  if (trial.status !== 'completed') {
    const reasons =
      rules && trial.reason === 'training_constraints'
        ? violations(trial, rules, t, false)
        : [];
    return [t(trial.status), reasons.join(' · ') || t(trial.reason ?? '—')];
  }
  const winner = fold.trials.find((item) => isSelected(item, fold));
  if (!winner) return [t('Eligible'), '—'];
  if (isSelected(trial, fold))
    return [t('Selected'), t('Best eligible return')];
  return [
    t('Eligible'),
    t(
      trial.metrics?.net_return === winner.metrics?.net_return
        ? 'Lost tie-break'
        : 'Lower net return',
    ),
  ];
}

function validationIssues(
  strategy: Trial,
  benchmark: Trial,
  rules: Rules,
  t: Translate,
) {
  const reasons = violations(strategy, rules, t, true);
  if (benchmark.status !== 'completed' || !benchmark.metrics)
    reasons.push(t('Benchmark unavailable'));
  return reasons;
}
export function validationReason(
  strategy: Trial,
  benchmark: Trial,
  rules: Rules | undefined,
  t: Translate,
) {
  if (!rules) return t(strategy.reason ?? benchmark.reason ?? '—');
  return (
    validationIssues(strategy, benchmark, rules, t).join(' · ') ||
    t(rules.aggregate ? 'Local checks passed' : 'Passed')
  );
}

export function conclusion(report: ExperimentReport, t: Translate) {
  if (report.proposed_periods || report.proposed_threshold != null)
    return t('Validation passed. Candidate for independent testing.');
  if (!report.folds.length || !report.rules) return '';
  const missing = report.folds.filter((fold) => !fold.validation.length).length;
  if (missing)
    return (
      t('Windows without an eligible candidate') +
      ' · ' +
      missing +
      ' / ' +
      report.folds.length
    );
  if (report.rules.aggregate) return aggregateReason(report, report.rules, t);
  const rules = report.rules;
  const checks = report.folds.flatMap((fold) => fold.validation);
  const failed = checks.filter(
    ({ strategy, benchmark }) =>
      validationIssues(strategy, benchmark, rules, t).length > 0,
  ).length;
  const issues: string[] = [];
  if (failed)
    issues.push(
      t('Failed validation checks') + ' · ' + failed + ' / ' + checks.length,
    );
  if (report.compounded_net_return != null) {
    const net = Number(report.compounded_net_return);
    if (net <= 0) issues.push(t('Compounded return is not positive'));
    if (
      report.compounded_benchmark_return != null &&
      net <= Number(report.compounded_benchmark_return)
    )
      issues.push(t('Did not beat buy and hold'));
  }
  return issues.join(' · ');
}

function aggregateReason(report: ExperimentReport, rules: Rules, t: Translate) {
  const limits = rules.aggregate;
  if (!limits) return '';
  const issues: string[] = [];
  if (report.folds.length < limits.folds)
    issues.push(
      t('Validation windows') +
        ' ' +
        report.folds.length +
        ' < ' +
        limits.folds,
    );
  for (const scenario of report.scenarios) {
    let fills = 0,
      wins = 0,
      net = 1,
      baseline = 1;
    const failures: string[] = [];
    for (const fold of report.folds) {
      const pair = fold.validation.find((row) => row.scenario === scenario);
      if (
        !pair?.strategy.metrics ||
        !pair.benchmark.metrics ||
        validationIssues(pair.strategy, pair.benchmark, rules, t).length
      ) {
        failures.push(t('See window checks'));
        break;
      }
      const actual = Number(pair.strategy.metrics.net_return);
      const other = Number(pair.benchmark.metrics.net_return);
      fills += pair.strategy.metrics.fills;
      wins += Number(actual > other);
      net *= 1 + actual;
      baseline *= 1 + other;
    }
    if (!failures.length) {
      if (fills < limits.fills)
        failures.push(t('Fills') + ' ' + fills + ' < ' + limits.fills);
      if (wins < limits.wins)
        failures.push(
          t('Windows beating benchmark') + ' ' + wins + ' < ' + limits.wins,
        );
      if (net <= 1) failures.push(t('Compounded return is not positive'));
      if (net <= baseline) failures.push(t('Did not beat buy and hold'));
    }
    if (failures.length) issues.push(t(scenario) + ' · ' + failures.join(', '));
  }
  if (!issues.length && limits.lower !== undefined)
    issues.push(
      t('Check the 95% lower bounds') +
        ' > ' +
        Number(limits.lower) * 100 +
        ' pp',
    );
  return issues.join(' / ') || t('Aggregate validation criteria not met.');
}
