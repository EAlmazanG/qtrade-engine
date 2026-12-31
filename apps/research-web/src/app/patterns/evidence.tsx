import { useLocale } from '../locale';
import type { Effect } from './robustness';

export function basisPoints(value: number | null, language: string) {
  if (value === null) return '—';
  return value.toLocaleString(
    language,
    Math.abs(value) < 0.01
      ? { maximumSignificantDigits: 3 }
      : { maximumFractionDigits: 2 },
  );
}

export function probability(value: number | null, language: string) {
  if (value === null) return '—';
  const rounded = value.toLocaleString(language, {
    maximumSignificantDigits: 4,
  });
  const cutoff = (0.05).toLocaleString(language);
  return value > 0.05 && rounded === cutoff ? '> ' + cutoff : rounded;
}

export function PeriodComparison({
  discovery,
  validation,
  family,
}: {
  discovery: Effect;
  validation: Effect;
  family: number;
}) {
  const { t, language } = useLocale();
  const minimum = Math.max(12, Math.ceil(Math.log2(40 * family)));
  const checks: [string, (v: Effect) => string, (v: Effect) => boolean][] = [
    ['Pairs', (v) => String(v.pairs), (v) => v.pairs < 30],
    ['Non-tied blocks', (v) => String(v.blocks), (v) => v.blocks < minimum],
    [
      'positive blocks',
      (v) => (v.blocks ? v.wins + '/' + v.blocks : '—'),
      (v) => v.blocks > 0 && v.wins * 2 <= v.blocks,
    ],
    [
      'Net (bps)',
      (v) => basisPoints(v.net, language),
      (v) => v.net !== null && v.net <= 0,
    ],
    [
      'Excess (bps)',
      (v) => basisPoints(v.excess, language),
      (v) => v.excess !== null && v.excess <= 0,
    ],
    [
      'Adjusted sign test',
      (v) => probability(v.adjusted, language),
      (v) => v.adjusted !== null && v.adjusted > 0.05,
    ],
  ];
  return (
    <table className="period-comparison">
      <thead>
        <tr>
          <th scope="col">{t('Evidence')}</th>
          <th scope="col">{t('Discovery')}</th>
          <th scope="col">{t('Validation')}</th>
        </tr>
      </thead>
      <tbody>
        {checks.map(([name, format, failed]) => (
          <tr key={name}>
            <th scope="row">
              {t(name)}
              {name === 'Pairs'
                ? ' ≥ 30'
                : name === 'Non-tied blocks'
                  ? ' ≥ ' + minimum
                  : ''}
            </th>
            {[discovery, validation].map((effect, i) => (
              <td key={i}>
                {failed(effect) ? (
                  <strong className="rb-sensitive">
                    <span aria-label={t('Below requirements')} role="img">
                      !{' '}
                    </span>
                    {format(effect)}
                  </strong>
                ) : (
                  format(effect)
                )}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function ReplayScope({
  source,
  short = false,
}: {
  source?: string;
  short?: boolean;
}) {
  const { t } = useLocale();
  if (short)
    return (
      <p>
        {t(
          'Short signals cannot be replayed. Borrowing and financing are excluded.',
        )}
      </p>
    );
  if (!source?.startsWith('pattern-')) return null;
  return (
    <small>
      {t('Patterns only. Use a matching execution history for backtesting.')}
    </small>
  );
}
