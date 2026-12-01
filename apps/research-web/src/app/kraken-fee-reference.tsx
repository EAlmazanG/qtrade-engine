import type { Dataset } from './research-contract';

const takerFeeBps = '80';

export function KrakenFeeReference({
  dataset,
  apply,
}: {
  dataset: Dataset | undefined;
  apply: (commissionBps: string) => void;
}) {
  if (
    dataset?.source_format !== 'kraken-ohlcvt' &&
    dataset?.source_format !== 'kraken-ohlc-rest'
  ) {
    return null;
  }

  return (
    <div>
      <button type="button" onClick={() => apply(takerFeeBps)}>
        Apply {takerFeeBps} bps taker commission
      </button>
      <p className="dataset-period">
        {'Kraken Pro Spot entry tier · verified 1 Dec 2026 · '}
        <a
          href="https://www.kraken.com/pro/fees"
          target="_blank"
          rel="noreferrer"
        >
          Fee schedule
        </a>
      </p>
    </div>
  );
}
