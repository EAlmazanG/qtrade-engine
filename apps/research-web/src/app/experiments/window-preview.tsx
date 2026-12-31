import { useState } from 'react';
import { useLocale } from '../locale';
import type { Estimate } from './estimate';

export function WindowPreview({
  preview,
  bars,
}: {
  preview: Estimate;
  bars: number;
}) {
  const { t, language } = useLocale();
  const [offset, setOffset] = useState(0);
  const { plan, count } = preview;
  const {
    training_bars: train,
    test_bars: test,
    gap_bars: gap,
    warmup_bars: warm,
  } = plan;
  const index = Math.min(count - 1, offset);
  const visible = Math.min(count, 5);
  const start = Math.min(
    Math.floor(index / visible) * visible,
    count - visible,
  );
  const training = index * test + warm;
  const validation = training + train + gap;
  const unused = bars - warm - train - gap - count * test;
  const number = (n: number) => n.toLocaleString(language);
  const range = (from: number, length: number) =>
    length === 1
      ? number(from + 1)
      : number(from + 1) + '–' + number(from + length);

  return (
    <section className="window-preview" aria-label={t('Validation windows')}>
      <div className="window-summary">
        <strong>
          {number(count)} {t('complete windows ·')} {number(count * test)}{' '}
          {t('validation bars')}
        </strong>
        {unused > 0 && (
          <small>
            {t('Unused at the end')} · {number(unused)} {t('bars')}
          </small>
        )}
      </div>
      <div className="folds">
        {Array.from({ length: visible }, (_, i) => {
          const id = start + i;
          return (
            <button
              type="button"
              key={id}
              aria-label={t('Window') + ' ' + (id + 1)}
              aria-pressed={id === index}
              onClick={() => setOffset(id)}
            >
              <span>{id + 1}</span>
              <span
                aria-hidden="true"
                style={{
                  gridTemplateColumns: [
                    i * test,
                    warm,
                    train,
                    gap,
                    test,
                    (visible - i - 1) * test,
                  ]
                    .map((n) => n + 'fr')
                    .join(' '),
                }}
              >
                <i />
                <i className="warm" />
                <i className="train" />
                <i className="gap" />
                <i className="test" />
                <i />
              </span>
            </button>
          );
        })}
      </div>
      {count > visible && (
        <input
          className="window-slider"
          type="range"
          min={1}
          max={count}
          value={index + 1}
          aria-label={t('Inspect window')}
          onChange={(event) => setOffset(Number(event.target.value) - 1)}
        />
      )}
      <div className="window-detail" aria-live="polite">
        <small>
          {t('Window')} {index + 1} / {count} · {t('Bar numbers')}
        </small>
        <dl>
          <div>
            <dt>
              <i className="train" />
              {t('Training')}
            </dt>
            <dd>{range(training, train)}</dd>
            {warm > 0 && (
              <dd>
                <i className="warm" />
                {t('Warm-up')} · {range(training - warm, warm)}
              </dd>
            )}
          </div>
          {gap > 0 && (
            <div>
              <dt>
                <i className="gap" />
                {t('Gap')}
              </dt>
              <dd>{range(training + train, gap)}</dd>
            </div>
          )}
          <div>
            <dt>
              <i className="test" />
              {t('Validation')}
            </dt>
            <dd>{range(validation, test)}</dd>
            {warm > 0 && (
              <dd>
                <i className="warm" />
                {t('Warm-up')} · {range(validation - warm, warm)}
              </dd>
            )}
          </div>
        </dl>
      </div>
    </section>
  );
}
