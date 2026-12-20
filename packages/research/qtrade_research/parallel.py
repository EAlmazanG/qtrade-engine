"""Bound the number of development windows transferred to isolated workers."""

import os
from collections.abc import Callable, Iterator
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from decimal import Context, localcontext
from multiprocessing import get_context
from typing import Protocol

from qtrade_research.experiment import (
    CandleWindow,
    ExperimentCancelledError,
    Fold,
    FoldReport,
    Window,
    _score_fold,
)
from qtrade_research.experiment_spec import ExperimentSpec

MAX_WORKERS = 4
MAX_IN_FLIGHT_BARS = 200_000


class StopFlag(Protocol):
    def is_set(self) -> bool: ...


_stop: StopFlag | None = None


def _initialize(stop: StopFlag) -> None:
    global _stop
    _stop = stop


def _check() -> None:
    if _stop is not None and _stop.is_set():
        raise ExperimentCancelledError


def _run(
    fold: Fold, spec: ExperimentSpec, training: CandleWindow, validation: CandleWindow
) -> FoldReport:
    _check()
    with localcontext(Context(prec=34)):
        return _score_fold(
            fold,
            spec,
            training,
            lambda: validation,
            validation.scored[0].opened_at,
            validation.scored[-1].closed_at,
            _check,
        )


def worker_count(requested: int, spec: ExperimentSpec, folds: int, work: int) -> int:
    if not 0 <= requested <= MAX_WORKERS:
        raise ValueError("Choose zero for automatic scheduling or one to four workers")
    plan = spec.windows
    bars = plan.training_bars + plan.test_bars + 2 * plan.warmup_bars
    if not requested and (work < 500_000 or work < folds * bars * 6):
        return 1
    return max(
        1, min(requested or MAX_WORKERS, os.cpu_count() or 1, folds, MAX_IN_FLIGHT_BARS // bars)
    )


def parallel_folds(
    folds: tuple[Fold, ...],
    spec: ExperimentSpec,
    read_window: Callable[[Window], CandleWindow],
    workers: int,
    checkpoint: Callable[[], None] | None,
    poll: Callable[[], None] | None,
) -> tuple[FoldReport, ...]:
    context = get_context("spawn")
    stop = context.Event()
    queued: Iterator[tuple[int, Fold]] = enumerate(folds)
    pending: dict[Future[FoldReport], int] = {}
    finished: dict[int, FoldReport] = {}
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=context, initializer=_initialize, initargs=(stop,)
    ) as pool:
        try:
            while len(finished) < len(folds):
                if poll:
                    poll()
                while len(pending) < workers:
                    task = next(queued, None)
                    if task is None:
                        break
                    index, fold = task
                    future = pool.submit(
                        _run, fold, spec, read_window(fold.training), read_window(fold.validation)
                    )
                    pending[future] = index
                done, _ = wait(pending, timeout=0.25, return_when=FIRST_COMPLETED)
                for future in done:
                    result = future.result()
                    finished[pending.pop(future)] = result
                    if checkpoint:
                        for _ in range(len(result.trials) + 2 * len(result.validation)):
                            checkpoint()
        finally:
            stop.set()
            for future in pending:
                future.cancel()
    return tuple(finished[index] for index in range(len(folds)))
