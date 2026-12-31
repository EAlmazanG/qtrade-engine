import { schedulePoll } from './poll';

afterEach(() => {
  jest.useRealTimers();
  jest.restoreAllMocks();
});

test('suspends refresh while hidden and resumes once without leaving a timer', () => {
  jest.useFakeTimers();
  const hidden = jest.spyOn(document, 'hidden', 'get').mockReturnValue(false);
  const controller = new AbortController();
  const run = jest.fn();
  schedulePoll(controller.signal, 5000, run);
  hidden.mockReturnValue(true);
  document.dispatchEvent(new Event('visibilitychange'));
  jest.advanceTimersByTime(6000);
  expect(run).not.toHaveBeenCalled();
  hidden.mockReturnValue(false);
  document.dispatchEvent(new Event('visibilitychange'));
  document.dispatchEvent(new Event('visibilitychange'));
  jest.advanceTimersByTime(6000);
  expect(run).toHaveBeenCalledTimes(1);
});

test('navigation cancels pending work even when the tab becomes visible again', () => {
  jest.useFakeTimers();
  const controller = new AbortController();
  const run = jest.fn();
  schedulePoll(controller.signal, 600, run);
  controller.abort();
  document.dispatchEvent(new Event('visibilitychange'));
  jest.runAllTimers();
  expect(run).not.toHaveBeenCalled();
});
