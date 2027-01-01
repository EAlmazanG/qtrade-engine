import { useEffect, useMemo, useRef, useState } from 'react';
import { exactDecimal, useLocale } from './locale';
import type { Equity } from './research-contract';

export function* visibleIndices(values: Float64Array, width: number) {
  const length = values.length;
  if (length <= 2 * width) {
    yield* values.keys();
    return;
  }
  yield 0;
  const stride = Math.ceil((length - 2) / width);
  for (let start = 1; start < length - 1; start += stride) {
    let low = start,
      high = start;
    const stop = Math.min(start + stride, length - 1);
    for (let i = start + 1; i < stop; i++) {
      if (values[i] < values[low]) low = i;
      if (values[i] > values[high]) high = i;
    }
    yield Math.min(low, high);
    if (high !== low) yield Math.max(low, high);
  }
  yield length - 1;
}

export function EquityChart({
  points,
  currency,
  initial,
}: {
  points: Equity[];
  currency: string;
  initial: number;
}) {
  const { t, language } = useLocale();
  const [cursor, setCursor] = useState({ initial, index: initial });
  if (cursor.initial !== initial) setCursor({ initial, index: initial });
  const index = cursor.index;
  function setIndex(next: number) {
    if (next !== index) setCursor({ initial, index: next });
  }
  const point = points[index];
  const left = (index / Math.max(1, points.length - 1)) * 100 + '%';
  const equity = point
    ? exactDecimal(point.net_equity, language) + ' ' + currency
    : '';
  const time = point?.closed_at
    .replace('T', ' ')
    .replace(/(Z|\+00:00)$/, ' UTC');
  const canvas = useRef<HTMLCanvasElement>(null);
  const { values, min, max } = useMemo(() => {
    const values = Float64Array.from(points, (point) =>
      Number(point.net_equity),
    );

    let min = values[0];
    let max = min;
    for (const value of values) {
      min = Math.min(min, value);
      max = Math.max(max, value);
    }
    return { values, min, max };
  }, [points]);
  const tick = new Intl.NumberFormat(language, {
    maximumSignificantDigits: 10,
  });
  const levels = min === max ? [min] : [max, (min + max) / 2, min];
  useEffect(() => {
    const area = canvas.current;
    const context = area?.getContext('2d');
    if (
      !area ||
      !context ||
      !values.length ||
      !Number.isFinite(min) ||
      !Number.isFinite(max)
    )
      return;
    let previousWidth = 0,
      previousHeight = 0;
    const draw = () => {
      const width = area.clientWidth;
      const height = area.clientHeight;
      const scale = window.devicePixelRatio || 1;
      if (width * scale === previousWidth && height * scale === previousHeight)
        return;
      previousWidth = width * scale;
      previousHeight = height * scale;
      area.width = width * scale;
      area.height = height * scale;
      context.scale(scale, scale);
      const pad = 16;
      context.strokeStyle = '#d9e3df';
      for (let i = 0; i < 5; i += 1) {
        const y = pad + (i * (height - 2 * pad)) / 4;
        context.beginPath();
        context.moveTo(pad, y);
        context.lineTo(width - pad, y);
        context.stroke();
      }
      context.beginPath();
      context.strokeStyle = '#007652';
      context.lineWidth = 2;
      for (const index of visibleIndices(
        values,
        Math.max(1, width - 2 * pad),
      )) {
        const value = values[index];
        const x =
          pad + (index * (width - 2 * pad)) / Math.max(1, values.length - 1);
        const y =
          height -
          pad -
          (max === min ? 0.5 : (value - min) / (max - min)) *
            (height - 2 * pad);
        if (index === 0) context.moveTo(x, y);
        else context.lineTo(x, y);
      }
      context.stroke();
    };
    draw();
    const observer = new ResizeObserver(draw);
    observer.observe(area);
    return () => observer.disconnect();
  }, [values, min, max]);

  return (
    point && (
      <>
        <output className="readout">
          {time} · <strong>{equity}</strong> {t('· Bar')} {index + 1}
        </output>
        <div className="equity-plot">
          <div className="equity-scale" aria-hidden="true">
            {levels.map((level, i) => (
              <span key={i}>{tick.format(level)}</span>
            ))}
          </div>
          <div className="curve">
            <canvas
              ref={canvas}
              aria-label={t('Net equity at candle closes')}
              role="img"
            />
            <div className="probe">
              <span aria-hidden="true" style={{ left }} />
              <i
                style={{
                  top:
                    (min === max
                      ? 50
                      : (100 * (max - values[index])) / (max - min)) + '%',
                  left,
                }}
              />
              <input
                type="range"
                min={0}
                max={points.length - 1}
                aria-label={t('Inspect equity by bar')}
                aria-valuetext={time + ' · ' + equity}
                value={index}
                onChange={(event) => setIndex(Number(event.target.value))}
                onPointerMove={(event) => {
                  if (event.pointerType !== 'mouse') return;
                  const rect = event.currentTarget.getBoundingClientRect();
                  setIndex(
                    Math.round(
                      Math.min(
                        1,
                        Math.max(0, (event.clientX - rect.left) / rect.width),
                      ) *
                        (points.length - 1),
                    ),
                  );
                }}
              />
            </div>
          </div>
        </div>
        <p className="series-limits equity-times">
          {[points[0], points.at(-1)].map((bar, i) => (
            <span key={i}>{bar?.closed_at.slice(0, 16).replace('T', ' ')}</span>
          ))}
        </p>
      </>
    )
  );
}
