export function schedulePoll(
  signal: AbortSignal,
  delay: number,
  run: () => void,
) {
  if (signal.aborted) return;
  let timer: ReturnType<typeof setTimeout> | undefined;
  function clear() {
    clearTimeout(timer);
    document.removeEventListener('visibilitychange', resume);
    signal.removeEventListener('abort', clear);
  }
  function resume() {
    if (document.hidden) return;
    clear();
    run();
  }
  signal.addEventListener('abort', clear, { once: true });
  document.addEventListener('visibilitychange', resume);
  if (!document.hidden) timer = setTimeout(resume, delay);
}
