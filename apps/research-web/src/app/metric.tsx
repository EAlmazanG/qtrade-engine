import { Hint } from './parameter';
import { useLocale } from './locale';

const explanations: Record<string, string> = {
  'Net return': 'Account change after costs, relative to starting cash.',
  'Max drawdown': 'Largest decline from a peak at bar closes. Lower is better.',
  'Total costs': 'Gross minus net profit, including fees, spread and slippage.',
  Fills: 'Entries and exits count separately.',
  'Walk-forward return':
    'Each window uses its own training winner. The final proposal may differ.',
  'Buy and hold': 'Return from buying once and holding through the window.',
  'Fast / slow': 'Lengths of the short and long moving averages in bars.',
  Threshold:
    'Closing price that triggers entry. The strategy exits below this price.',
  'Fees and friction':
    'Total cost of commissions, assessments, spread and slippage.',
  Exposure: 'Percentage of bars with an open position.',
  Turnover: 'Total traded value divided by starting cash.',
  'Folds per block': 'Consecutive windows resampled together.',
  '95% lower bound': 'If the interval spans zero, the advantage is uncertain.',
};
export function Metric({ name, term = name }: { name: string; term?: string }) {
  const { t } = useLocale();
  const text = explanations[term === 'Drawdown' ? 'Max drawdown' : term];
  return (
    <span className="metric-name">
      {t(name)}
      {text && <Hint label={name} text={text} />}
    </span>
  );
}

export function ExperimentGlossary({ moving }: { moving: boolean }) {
  const { t } = useLocale();
  const terms = [
    moving ? 'Fast / slow' : 'Threshold',
    'Net return',
    'Buy and hold',
    'Max drawdown',
    'Fills',
    'Exposure',
    'Turnover',
    'Fees and friction',
  ];
  return (
    <details className="metric-glossary">
      <summary>{t('How to read these metrics')}</summary>
      <dl>
        {terms.map((term) => (
          <div key={term}>
            <dt>{t(term)}</dt>
            <dd>{t(explanations[term])}</dd>
          </div>
        ))}
        <div>
          <dt>{t('Percentage points')}</dt>
          <dd>{t('A return of 3% versus 1% gives a lead of 2 pp.')}</dd>
        </div>
      </dl>
    </details>
  );
}
