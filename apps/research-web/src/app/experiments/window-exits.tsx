import { useLocale } from '../locale';
import type { Fold } from './contract';

export function WindowExits({
  windows,
  currency,
  scenarioLabel,
}: {
  windows: { fold: Fold; index: number }[];
  currency: string;
  scenarioLabel: (scenario: string) => string;
}) {
  const { t, language } = useLocale();
  const rows = windows.flatMap(({ fold, index }) =>
    fold.validation.flatMap(({ scenario, strategy, benchmark }) => [
      { index, scenario, label: 'Strategy', trial: strategy },
      { index, scenario, label: 'Buy and hold', trial: benchmark },
    ]),
  );
  if (!rows.some(({ trial }) => trial.metrics?.terminal)) return null;
  const locale = language === 'es' ? 'es-ES' : 'en';
  const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 8 });
  const percent = new Intl.NumberFormat(locale, {
    style: 'percent',
    maximumFractionDigits: 4,
  });
  const title = t('Estimated sale at each window end');
  return (
    <details>
      <summary>{title}</summary>
      <p>
        {t(
          'Both sides use the last close and scenario costs. Selection uses the returns before this hypothetical sale.',
        )}
      </p>
      <div
        className="table-scroll"
        role="region"
        aria-label={title}
        tabIndex={0}
      >
        <table>
          <thead>
            <tr>
              {[
                'Window',
                'Costs',
                'Strategy',
                'At close',
                'After sale',
                'Estimated exit cost',
                'Open units',
                'Last close',
                'Closed trades',
                'Pending signal',
              ].map((label) => (
                <th key={label} scope="col">
                  {t(label)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(({ index, scenario, label, trial }) => {
              const metrics = trial.metrics;
              const exit = metrics?.terminal;
              return (
                <tr key={index + '-' + scenario + '-' + label}>
                  <td>{index + 1}</td>
                  <td>{scenarioLabel(scenario)}</td>
                  <th scope="row">{t(label)}</th>
                  {trial.status === 'completed' && metrics && exit ? (
                    <>
                      <td>{percent.format(Number(metrics.net_return))}</td>
                      <td>
                        {exit.liquidation_return === null
                          ? t('Insufficient cash')
                          : percent.format(Number(exit.liquidation_return))}
                      </td>
                      <td>
                        {number.format(Number(exit.exit_cost))} {currency}
                      </td>
                      <td>{number.format(Number(exit.quantity))}</td>
                      <td>
                        {number.format(Number(exit.mark))} {currency}
                      </td>
                      <td>{exit.closed_trades}</td>
                      <td>
                        {metrics.pending_side ? t(metrics.pending_side) : '—'}
                      </td>
                    </>
                  ) : (
                    <td colSpan={7}>
                      {trial.status === 'completed' ? '—' : t(trial.status)}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </details>
  );
}
