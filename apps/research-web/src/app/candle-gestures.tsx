import { useEffect, useRef, type PointerEvent } from 'react';
import { useLocale } from './locale';

export type View = { start: number; stop: number };
type Change = (next: View | ((current: View) => View)) => void;

function frame(
  view: View,
  total: number,
  scale: number,
  anchor: number,
  target = anchor,
) {
  const length = view.stop - view.start;
  const width = Math.min(total, Math.max(3, Math.round(length * scale)));
  const start = Math.max(
    0,
    Math.min(
      total - width,
      Math.round(view.start + length * anchor - width * target),
    ),
  );
  return { start, stop: start + width };
}
function fraction(element: HTMLElement, x: number) {
  const rect = element.getBoundingClientRect();
  return (((x - rect.left) / rect.width) * 900 - 25) / 850;
}

export function CandleGestures({
  view,
  initial,
  total,
  change,
  count,
  cursor,
  value,
  inspect,
  hintId,
}: {
  view: View;
  initial: View;
  total: number;
  change: Change;
  count: number;
  cursor: number;
  value: string;
  hintId: string;
  inspect: (index?: number) => void;
}) {
  const { t } = useLocale();
  const input = useRef<HTMLInputElement>(null);
  const touches = useRef(new Map<number, number>());
  const origin = useRef({ view, center: 0, distance: 0 });
  const lastTap = useRef(0);
  useEffect(() => {
    const node = input.current!;
    let delta = 0;
    let last = 0;
    function wheel(event: WheelEvent) {
      if (event.ctrlKey || event.metaKey || total <= 3 || !event.deltaY) return;
      event.preventDefault();
      if (event.timeStamp - last > 180) delta = 0;
      last = event.timeStamp;
      delta += event.deltaY * (event.deltaMode ? 16 : 1);
      if (Math.abs(delta) < 40) return;
      const scale = Math.exp(Math.max(-0.65, Math.min(0.65, delta / 220)));
      delta = 0;
      const anchor = Math.min(1, Math.max(0, fraction(node, event.clientX)));
      inspect(undefined);
      change((current) => frame(current, total, scale, anchor));
    }
    node.addEventListener('wheel', wheel, { passive: false });
    return () => node.removeEventListener('wheel', wheel);
  }, [change, total, inspect]);
  function gesture() {
    const [a, b = a] = touches.current.values();
    return { center: (a + b) / 2, distance: Math.abs(a - b) };
  }
  function point(event: PointerEvent<HTMLInputElement>) {
    const at = fraction(event.currentTarget, event.clientX);
    inspect(Math.max(0, Math.min(count - 1, Math.floor(at * count))));
    return at;
  }
  const hint = t('Drag to pan · Wheel or pinch to zoom · Double tap to reset');
  return (
    <input
      ref={input}
      type="range"
      min={0}
      max={count - 1}
      value={cursor}
      aria-label={t('Inspect candle')}
      aria-describedby={hintId}
      title={hint}
      aria-valuetext={value}
      onChange={(event) => inspect(Number(event.target.value))}
      onKeyDown={(event) => {
        const direction =
          event.key === 'ArrowLeft' ? -1 : event.key === 'ArrowRight' ? 1 : 0;
        if (direction && !event.shiftKey) {
          event.preventDefault();
          inspect(Math.min(count - 1, Math.max(0, cursor + direction)));
          return;
        }
        if (event.key === 'Home') change(initial);
        else if (['+', '=', '-'].includes(event.key))
          change(
            frame(
              view,
              total,
              event.key === '-' ? 1.4 : 0.7,
              (cursor + 0.5) / count,
            ),
          );
        else if (direction && event.shiftKey)
          change(frame(view, total, 1, 0, direction * -0.33));
        else return;
        event.preventDefault();
        inspect(undefined);
      }}
      onBlur={() => inspect(undefined)}
      onDoubleClick={() => {
        change(initial);
        inspect(undefined);
      }}
      onPointerDown={(event) => {
        if (event.button !== 0 || touches.current.size >= 2) return;
        event.preventDefault();
        const node = event.currentTarget;
        node.focus({ preventScroll: true });
        node.setPointerCapture(event.pointerId);
        touches.current.set(event.pointerId, point(event));
        origin.current = { view, ...gesture() };
        if (event.pointerType === 'touch') {
          if (
            touches.current.size === 1 &&
            lastTap.current &&
            event.timeStamp - lastTap.current < 320
          ) {
            change(initial);
            lastTap.current = 0;
          } else
            lastTap.current = touches.current.size === 1 ? event.timeStamp : 0;
        }
      }}
      onPointerMove={(event) => {
        if (!touches.current.has(event.pointerId)) {
          if (event.pointerType === 'mouse') point(event);
          return;
        }
        touches.current.set(
          event.pointerId,
          fraction(event.currentTarget, event.clientX),
        );
        const { center, distance } = gesture();
        const base = origin.current;
        if (
          !distance &&
          lastTap.current &&
          Math.abs(center - base.center) <= 0.01
        )
          return;
        lastTap.current = 0;
        const scale = base.distance
          ? base.distance / Math.max(0.01, distance)
          : 1;
        change(frame(base.view, total, scale, base.center, center));
        inspect(undefined);
      }}
      onLostPointerCapture={(event) => {
        touches.current.delete(event.pointerId);
        if (touches.current.size) origin.current = { view, ...gesture() };
      }}
      onPointerLeave={(event) => {
        if (event.pointerType === 'mouse') inspect(undefined);
      }}
    />
  );
}
