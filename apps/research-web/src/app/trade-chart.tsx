import { useEffect, useState, useId } from 'react';
import { request, type Equity, type Fill } from './research-contract';
import { CandleGestures, type View } from './candle-gestures';
import { useLocale } from './locale';

type Trade = { entry: Fill; exit?: Fill };
type Adjustment = { index: number; factor: number };
type Prices = {
  adjustments: Adjustment[];
  step: number;
  items: number[][];
  splits: number[];
};
export function tradeFor(fills: Fill[], index: number): Trade | undefined {
  const start = fills[index]?.signal.side === 'sell' ? index - 1 : index;
  const entry = fills[start],
    next = fills[start + 1];
  if (entry?.signal.side !== 'buy') return;
  return { entry, exit: next?.signal.side === 'sell' ? next : undefined };
}

export function barAt(points: Equity[], stamp: string, signal = false) {
  let lo = 0,
    hi = points.length;
  const time = Date.parse(stamp);
  while (lo < hi) {
    const mid = Math.floor((lo + hi) / 2);
    const close = Date.parse(points[mid].closed_at);
    if (close > time || (signal && close === time)) hi = mid;
    else lo = mid + 1;
  }
  return lo;
}

function readPrices(
  value: unknown,
  start: number,
  stop: number,
  adjusted: boolean,
): Prices {
  if (
    value &&
    typeof value === 'object' &&
    'start' in value &&
    value.start === start &&
    'stop' in value &&
    value.stop === stop &&
    'step' in value &&
    value.step === Math.ceil((stop - start) / 360) &&
    'items' in value &&
    Array.isArray(value.items) &&
    value.items.length === Math.ceil((stop - start) / value.step) &&
    'splits' in value &&
    Array.isArray(value.splits) &&
    value.splits.every(Number.isSafeInteger)
  ) {
    const items = value.items.map((row: unknown) => {
      if (
        !Array.isArray(row) ||
        row.length !== 4 ||
        !row.every(
          (price) =>
            typeof price === 'string' &&
            Number.isFinite(Number(price)) &&
            Number(price) > 0,
        )
      )
        throw new Error();
      return row.map(Number);
    });
    const splits = value.splits;
    const raw = 'adjustments' in value ? value.adjustments : [];
    if (!Array.isArray(raw) || (adjusted && raw.length !== splits.length))
      throw new Error();
    const adjustments = raw.map((item: unknown, i: number) => {
      if (
        !item ||
        typeof item !== 'object' ||
        !('index' in item) ||
        typeof item.index !== 'number' ||
        item.index !== splits[i] ||
        !('factor' in item) ||
        typeof item.factor !== 'string' ||
        !Number.isFinite(Number(item.factor)) ||
        Number(item.factor) <= 0
      )
        throw new Error();
      return { index: item.index, factor: Number(item.factor) };
    });
    return { step: value.step, items, splits: value.splits, adjustments };
  }
  throw new Error();
}

type Marker = { index: number; price?: number; side: 'buy' | 'sell' };
function markers(points: Equity[], fill: Fill): Marker[] {
  const side = fill.signal.side;
  return [
    { index: barAt(points, fill.signal.available_at, true), side },
    { index: barAt(points, fill.filled_at), price: Number(fill.price), side },
  ];
}
const time = (stamp: string) => stamp.slice(0, 16).replace('T', ' ');

function TradeTime({ stamp }: { stamp: string }) {
  const [day, clock] = time(stamp).split(' ');
  return (
    <time dateTime={stamp}>
      <span>{day}</span> <span>{clock} UTC</span>
    </time>
  );
}

export function TradeChart({
  side = 'buy',
  trade,
  points,
  runId,
  currency,
}: {
  side?: Fill['signal']['side'];
  trade: Trade;
  points: Equity[];
  runId: string;
  currency: string;
}) {
  const { t, language } = useLocale();
  const format = new Intl.NumberFormat(language, { maximumFractionDigits: 8 });
  const { entry, exit } = trade;
  const events = [
    ...markers(points, entry),
    ...(exit ? markers(points, exit) : []),
  ];
  const left = events[0].index;
  const right = exit ? events[3].index : points.length - 1;
  const padding = Math.max(3, Math.ceil((right - left) * 0.1));
  const initial = {
    start: Math.max(0, left - padding),
    stop: Math.min(points.length, right + 1 + padding),
  };
  const [focus, setFocus] = useState(side);
  const [view, setRange] = useState(initial);
  const [adjusted, setAdjusted] = useState(true);
  const [market, setMarket] = useState(false);
  return (
    <section className="trade" aria-label={t('Trade chart')}>
      <div className="trade-summary">
        {[entry, exit].map((fill, i) =>
          fill ? (
            <div key={fill.filled_at}>
              <button
                type="button"
                className={i ? 'loss' : 'gain'}
                aria-label={t(i ? 'Focus exit' : 'Focus entry')}
                onClick={() => {
                  setFocus(fill.signal.side);
                  const at = events[i * 2 + 1].index;
                  setRange({
                    start: Math.max(0, at - 8),
                    stop: Math.min(points.length, at + 9),
                  });
                }}
              >
                {t(i ? 'Exit' : 'Entry')} · {format.format(Number(fill.price))}{' '}
                {currency} ⌖
              </button>
              <TradeTime stamp={fill.filled_at} />
              <small>
                {t('Signal')} · <TradeTime stamp={fill.signal.available_at} />
              </small>
            </div>
          ) : (
            <strong key="open">{t('Still open')}</strong>
          ),
        )}
      </div>
      <Plot
        key={String(adjusted)}
        focus={focus}
        view={view}
        initial={initial}
        change={setRange}
        adjusted={adjusted}
        market={market}
        setAdjusted={setAdjusted}
        setMarket={setMarket}
        runId={runId}
        points={points}
        events={events}
      />
      {points.length > 3 && (
        <details className="chart-range">
          <summary>
            {t('Visible bars')} · {view.start + 1}–{view.stop} / {points.length}
          </summary>
          <ChartRange
            key={view.start + '-' + view.stop}
            view={view}
            initial={initial}
            total={points.length}
            change={setRange}
          />
        </details>
      )}
    </section>
  );
}

function ChartRange({
  view,
  initial,
  total,
  change,
}: {
  view: View;
  initial: View;
  total: number;
  change: (next: View) => void;
}) {
  const { t } = useLocale();
  const [first, setFirst] = useState(String(view.start + 1));
  const [last, setLast] = useState(String(view.stop));
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        event.currentTarget
          .closest('details')
          ?.querySelector('summary')
          ?.focus();
        change({ start: Number(first) - 1, stop: Number(last) });
      }}
    >
      <label>
        {t('First bar')}
        <input
          type="number"
          required
          min={1}
          max={total - 2}
          value={first}
          onChange={(event) => setFirst(event.target.value)}
        />
      </label>
      <label>
        {t('Last bar')}
        <input
          type="number"
          required
          min={Number(first) + 2}
          max={total}
          value={last}
          onChange={(event) => setLast(event.target.value)}
        />
      </label>
      <button type="submit">{t('Apply')}</button>
      <button
        type="button"
        onClick={(event) => {
          event.currentTarget
            .closest('details')
            ?.querySelector('summary')
            ?.focus();
          setFirst(String(initial.start + 1));
          setLast(String(initial.stop));
          change(initial);
        }}
      >
        {t('Reset')}
      </button>
    </form>
  );
}

function Plot({
  focus,
  adjusted,
  market,
  setAdjusted,
  setMarket,
  runId,
  view,
  initial,
  change,
  points,
  events,
}: {
  focus: Fill['signal']['side'];
  adjusted: boolean;
  market: boolean;
  setAdjusted: (v: boolean) => void;
  setMarket: (v: boolean) => void;
  runId: string;
  view: View;
  initial: View;
  change: React.Dispatch<React.SetStateAction<View>>;
  points: Equity[];
  events: Marker[];
}) {
  const { t, language } = useLocale();
  const hintId = useId();
  const [cache, setCache] = useState<Prices & View>();
  const [attempt, retry] = useState(0);
  const [failure, setFailure] = useState<string>();
  const [hover, setHover] = useState<number>();
  const ready =
    cache &&
    (cache.step === 1
      ? cache.start <= view.start && cache.stop >= view.stop
      : view.start === cache.start && view.stop === cache.stop);
  const extra = Math.max(0, Math.floor((360 - (view.stop - view.start)) / 2));
  const first = Math.max(0, view.start - extra);
  const last = Math.min(points.length, view.stop + extra);
  const url =
    'runs/' +
    runId +
    '/candles?start=' +
    first +
    '&stop=' +
    last +
    '&adjusted=' +
    adjusted;
  useEffect(() => {
    if (ready) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      void request(url, { signal: controller.signal })
        .then((value) => {
          if (!controller.signal.aborted) {
            setCache({
              ...readPrices(value, first, last, adjusted),
              start: first,
              stop: last,
            });
            setFailure(undefined);
          }
        })
        .catch(() => {
          if (!controller.signal.aborted) setFailure(url);
        });
    }, 60);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [url, first, last, ready, adjusted, attempt]);
  if (!ready && failure === url)
    return (
      <div className="trade-loading" role="alert">
        {t('Historical prices unavailable')}
        <button
          type="button"
          onClick={() => {
            setFailure(undefined);
            retry(attempt + 1);
          }}
        >
          {t('Retry')}
        </button>
      </div>
    );
  if (!cache)
    return (
      <div className="trade-loading" role="status">
        {t('Loading candles…')}
      </div>
    );
  const { start, stop } = ready ? view : cache;
  const { step } = cache;
  const splits = cache.splits.filter((index) => index >= start && index < stop);
  const adjustments = cache.adjustments.filter((split) => split.index < stop);
  // Undo splits beyond the viewport so the last visible bar sets the price basis.
  const future = cache.adjustments.reduce(
    (factor, split) => (split.index >= stop ? factor * split.factor : factor),
    1,
  );
  const rows =
    step === 1
      ? cache.items.slice(start - cache.start, stop - cache.start)
      : cache.items;
  const items =
    future === 1 ? rows : rows.map((row) => row.map((price) => price / future));
  const visible = events
    .filter((event) => event.index >= start && event.index < stop)
    .map((event) => ({
      ...event,
      price:
        event.price === undefined
          ? undefined
          : adjustments.reduce(
              (price, split) =>
                event.index < split.index ? price * split.factor : price,
              event.price,
            ),
    }));
  const prices = market ? [] : visible.flatMap((event) => event.price ?? []);
  const high = Math.max(...prices, ...items.map((row) => row[1]));
  const low = Math.min(...prices, ...items.map((row) => row[2]));
  const y = (price: number) =>
    high === low ? 110 : 18 + (184 * (high - price)) / (high - low);
  const width = 850 / items.length;
  const x = (index: number) => 25 + (index + 0.5) * width;
  const group = (index: number) => Math.floor((index - start) / step);
  const focused = focus === 'sell' && events[3] ? events[3] : events[1];
  const cursor = Math.max(
    0,
    Math.min(items.length - 1, hover ?? group(focused.index)),
  );
  const selected = items[cursor];
  const ticks =
    high === low
      ? [high]
      : Array.from({ length: 5 }, (_, i) => high - ((high - low) * i) / 4);
  const position = (index: number) => x(group(index)) / 9 + '%';
  const from = Math.max(0, x(group(events[1].index)));
  const to = events[3] ? Math.min(900, x(group(events[3].index))) : 900;
  const axis = new Intl.NumberFormat(language, {
    minimumFractionDigits: 2,
    maximumFractionDigits: Math.min(
      8,
      Math.max(2, Math.ceil(-Math.log10((high - low) / 4)) + 1),
    ),
  });

  const quote = selected.map(
    (price, i) =>
      t(['Open price', 'High', 'Low', 'Close price'][i]) +
      ' ' +
      axis.format(price),
  );
  const label =
    time(points[Math.min(start + (cursor + 1) * step, stop) - 1].closed_at) +
    ' UTC';
  return (
    <>
      <div className="chart-options">
        <div>
          {!market && (
            <>
              <i /> {t('Signal')} <b>{t('● Execution')}</b>
            </>
          )}{' '}
          {step > 1 && (
            <span>
              {step} {t('bars per candle')}
            </span>
          )}
        </div>
        {splits.length > 0 && (
          <label>
            <i className="split-key" />
            {t('Stock split')}{' '}
            <select
              aria-label={t('Price basis')}
              value={adjusted ? 'adjusted' : 'raw'}
              onChange={(e) => setAdjusted(e.target.value === 'adjusted')}
            >
              <option value="adjusted">{t('Adjusted prices')}</option>
              <option value="raw">{t('Original prices')}</option>
            </select>
          </label>
        )}
        <label>
          <input
            type="checkbox"
            checked={market}
            onChange={(e) => setMarket(e.target.checked)}
          />
          {t('Candles only')}
        </label>
      </div>
      <div className="quote">
        <strong>
          {t('Closing time (UTC)')} · {label.slice(0, -4)}
        </strong>
        {quote.map((value, i) => (
          <span key={i}>{value}</span>
        ))}
      </div>
      <div
        className="ohlc"
        aria-busy={!ready}
        style={{
          marginInlineEnd:
            'calc(' +
            (1 + Math.max(...ticks.map((price) => axis.format(price).length))) +
            'ch + 8px)',
        }}
      >
        <svg
          viewBox="0 0 900 220"
          preserveAspectRatio="none"
          role="img"
          aria-label={t('Trade chart')}
        >
          {!market && to > from && (
            <path
              d={'M' + from + ' 0H' + to + 'V220H' + from + 'Z'}
              fill="#00835f0d"
            />
          )}
          {ticks.map(y).map((at) => (
            <path key={at} d={'M0 ' + at + 'H900'} stroke="#dce6e1" />
          ))}
          {items.map(([open, high, low, close], i) => {
            const color = close >= open ? '#007652' : '#b24d32';
            const body = Math.min(19, width * 0.68);
            return (
              <g key={i}>
                <line
                  x1={x(i)}
                  x2={x(i)}
                  y1={y(high)}
                  y2={y(low)}
                  stroke={color}
                  strokeWidth="1.5"
                />
                <rect
                  x={x(i) - body / 2}
                  y={Math.min(y(open), y(close))}
                  width={body}
                  height={Math.max(1.7, Math.abs(y(open) - y(close)))}
                  fill={color}
                />
              </g>
            );
          })}
          {splits.map((index) => (
            <line
              key={index}
              x1={x(group(index)) - width / 2}
              x2={x(group(index)) - width / 2}
              y2={220}
              stroke="#895f18"
              strokeDasharray="2 3"
            />
          ))}
          {!market &&
            visible.map(({ index, price, side }, i) => {
              const at =
                x(group(index)) +
                (price === undefined ? Math.min(width * 0.34, 18) : 0);
              const color = side === 'buy' ? '#006649' : '#a73820';
              return price === undefined ? (
                <line
                  key={i}
                  x1={at}
                  x2={at}
                  y2={220}
                  stroke={color}
                  strokeDasharray="5 4"
                  strokeWidth={2}
                />
              ) : (
                <g key={i}>
                  <line
                    x1={at}
                    x2={at}
                    y1={y(price)}
                    y2={y(items[group(index)][0])}
                    stroke={color}
                    strokeDasharray="2 2"
                  />
                  <circle
                    cx={at}
                    cy={y(price)}
                    r={7}
                    fill={color}
                    stroke="white"
                    strokeWidth={2}
                  />
                </g>
              );
            })}
          <line
            x1={0}
            x2={900}
            y1={y(selected[3])}
            y2={y(selected[3])}
            stroke="#71827c"
            strokeDasharray="3 5"
          />{' '}
          <line x1={x(cursor)} x2={x(cursor)} y2="220" stroke="#71827c" />
        </svg>
        {ticks.map((price) => (
          <span key={price} style={{ top: y(price) / 2.2 + '%' }}>
            {axis.format(price)}
          </span>
        ))}
        {!market &&
          visible.map(({ index, price, side }) =>
            price === undefined ? null : (
              <div
                key={side}
                className={'fill-tag ' + side}
                style={{
                  left: position(index),
                  top: y(price) / 2.2 + '%',
                  transform:
                    'translate(' +
                    (x(group(index)) > 450 ? 'calc(-100% - 9px)' : '9px') +
                    ',' +
                    (side === 'buy' ? '-105%' : '5%') +
                    ')',
                }}
              >
                {t(side === 'buy' ? 'Entry' : 'Exit')} · {axis.format(price)}
              </div>
            ),
          )}
        <CandleGestures
          hintId={hintId}
          view={view}
          initial={initial}
          change={change}
          total={points.length}
          count={items.length}
          cursor={cursor}
          value={label + ' ' + quote.join(', ')}
          inspect={setHover}
        />
      </div>
      <div className="series-limits">
        <span>{time(points[Math.min(start + step, stop) - 1].closed_at)}</span>
        {items.length > 4 && (
          <span className="mid-time">
            {time(
              points[start + (Math.floor(items.length / 2) + 1) * step - 1]
                .closed_at,
            )}
          </span>
        )}
        {items.length > 1 && <span>{time(points[stop - 1].closed_at)}</span>}
      </div>
      <div className="gesture-hint" id={hintId}>
        {!ready ? (
          t('Loading candles…')
        ) : (
          <>
            <span>
              {t('Drag to pan · Wheel or pinch to zoom · Double tap to reset')}
            </span>
            <span>
              {t(
                'Arrows to inspect · Shift + arrows to pan · +/− to zoom · Home to reset',
              )}
            </span>
          </>
        )}
      </div>
    </>
  );
}
