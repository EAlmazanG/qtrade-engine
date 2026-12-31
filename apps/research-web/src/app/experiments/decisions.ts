import type {
  ExperimentReport,
  Fold,
  Failure,
  Trial,
  WindowChecks,
} from './contract';

type Translate = (value: string) => string;

function percentage(value: Failure['actual']) {
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(String(value));
  if (!match)
    return new Intl.NumberFormat('en', {
      style: 'percent',
      maximumSignificantDigits: 15,
    }).format(Number(value));
  const fraction = (match[3] ?? '').padEnd(2, '0');
  const units = (match[2] + fraction.slice(0, 2)).replace(/^0+(?=\d)/, '');
  const tail = fraction.slice(2).replace(/0+$/, '');
  return match[1] + units + (tail ? '.' + tail : '') + '%';
}

function explanation(issue: Failure, t: Translate) {
  const { actual, limit } = issue;
  switch (issue.code) {
    case 'missing':
      return (
        t('Windows without an eligible candidate') +
        ' · ' +
        actual +
        ' / ' +
        limit
      );
    case 'simulation':
      return t('simulation_error');
    case 'benchmark':
      return t('Benchmark unavailable');
    case 'tie':
      return t('Lost tie-break');
    case 'orders':
      return t('Rejected orders') + ' · ' + actual;
    case 'fills':
      return t('Fills') + ' ' + actual + ' < ' + limit;
    case 'wins':
      return t('Windows beating benchmark') + ' ' + actual + ' < ' + limit;
    case 'windows':
      return t('Validation windows') + ' ' + actual + ' < ' + limit;
    case 'drawdown':
      return (
        t('Drawdown') + ' ' + percentage(actual) + ' > ' + percentage(limit)
      );
    case 'return':
      return t('Net return') + ' ' + percentage(actual) + ' ≤ 0%';
    case 'compound':
      return t('Compounded return') + ' ' + percentage(actual) + ' ≤ 0%';
    case 'excess':
      return (
        t('Did not beat buy and hold') +
        ' · ' +
        percentage(actual) +
        ' ≤ ' +
        percentage(limit)
      );
    case 'lower':
      return (
        t('95% interval') +
        ' · ' +
        t('Block length') +
        ' ' +
        issue.block_length +
        ' · [' +
        percentage(actual) +
        ', ' +
        percentage(issue.upper_95) +
        '] · ' +
        t('Required lower bound') +
        ' > ' +
        percentage(limit)
      );
  }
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
  checks: WindowChecks | undefined,
  t: Translate,
) {
  const issues = checks?.training[trial.id]
    ?.map((issue) => explanation(issue, t))
    .join(' · ');
  if (trial.status !== 'completed')
    return [t(trial.status), issues || t(trial.reason ?? '—')];
  if (isSelected(trial, fold))
    return [t('Selected'), t('Best eligible return')];
  return [t('Eligible'), issues || (checks ? t('Lower net return') : '—')];
}

export function validationReason(
  issues: Failure[] | undefined,
  aggregate: boolean,
  t: Translate,
) {
  if (!issues) return '—';
  return (
    issues.map((issue) => explanation(issue, t)).join(' · ') ||
    t(aggregate ? 'Local checks passed' : 'Passed')
  );
}

export function verdict(report: ExperimentReport) {
  if (
    report.folds.length &&
    report.folds.every((fold) => !fold.validation.length)
  )
    return 'No validation';
  if (report.proposed_periods || report.proposed_threshold != null)
    return 'Candidate for independent validation';
  return report.decision ? 'Validation failed' : 'No candidate';
}

export function conclusion(
  report: ExperimentReport,
  t: Translate,
  scenarioLabel: Translate = t,
) {
  if (report.proposed_periods || report.proposed_threshold != null)
    return t('Validation passed. Candidate for independent testing.');
  if (!report.folds.length) return '';
  if (!report.decision)
    return t('No candidate. This report predates detailed checks.');
  const reasons = report.decision.failures.map(
    (issue) =>
      (issue.scenario ? scenarioLabel(issue.scenario) + ' · ' : '') +
      explanation(issue, t),
  );
  const failed = report.decision.windows.flatMap((row) =>
    Object.entries(row.validation)
      .filter(([, issues]) => issues.length)
      .map(([scenario, issues]) => ({ window: row.window, scenario, issues })),
  );
  const first = failed[0];
  if (first)
    reasons.unshift(
      t('Failed validation checks') +
        ' · ' +
        failed.length +
        ' · ' +
        t('Window') +
        ' ' +
        first.window +
        ' · ' +
        scenarioLabel(first.scenario) +
        ' · ' +
        first.issues.map((issue) => explanation(issue, t)).join(' · '),
    );
  return reasons.join('\n') || t('Aggregate validation criteria not met.');
}

export function formatDecision(text: string, language: string) {
  const percent = /-?\d+(?:\.\d+)?%/g;
  const values = text.match(percent);
  if (!values) return text;
  const local = (value: string) =>
    language === 'es' ? value.replace('.', ',').replace('%', ' %') : value;
  const number = new Intl.NumberFormat(language, {
    maximumFractionDigits: 4,
    useGrouping: false,
  });
  const compact = (value: string) =>
    number.format(Number(value.slice(0, -1))) +
    (language === 'es' ? ' %' : '%');
  const rounded = values.map(compact);
  if (
    new Set(rounded).size !== new Set(values).size ||
    values.some(
      (value, i) =>
        Number(value.slice(0, -1)) !== 0 &&
        ['0%', '-0%', '0 %', '-0 %'].includes(rounded[i]),
    )
  )
    return text.replace(percent, local);
  return text.replace(percent, compact);
}
