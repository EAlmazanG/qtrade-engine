"""Optimistic matching bounds using only development history metadata."""

from collections.abc import Sequence

from qtrade_engine.pattern_context import (
    HOURS,
    MINUTES,
    Condition,
    frames,
    validate_conditions,
    warmup,
)

from qtrade_research.pattern_lab import (
    DEFAULT_HORIZONS,
    MIN_PAIRS,
    contrasts,
    matching_limits,
    minimum_blocks,
    native_block,
    study_family,
)
from qtrade_research.pattern_links import Link
from qtrade_research.pattern_robustness import GROUP_WIDTH, Plan, frame_limits


def minimum_history(block: int, width: int, required: int, validation: bool) -> int | None:
    slots = block // width
    if not slots:
        return None
    full, tail = divmod(MIN_PAIRS - 1, slots)
    bars = max((required - 1) * block + width, full * block + (tail + 1) * width)
    # Invert ceil(3 * size / 10) for the validation partition.
    return (bars - 1) * 10 // 3 + 1 if validation else bars


def context_minimum(link: Link, controls: int, required_blocks: int) -> int:
    rule = Condition.parse(link.condition)
    sizes = frames(link.source)
    # Calendar periods and shortened sessions have no fixed number of native bars.
    fixed = sizes is HOURS or (sizes is MINUTES and rule.frame != "1d")
    width = sizes[rule.frame] if fixed else 1
    startup = max(1, warmup(rule.event)) + rule.window + rule.lag - 2
    observations = 2 * max(MIN_PAIRS, required_blocks) * (controls + 1)
    return width * (startup + observations)


def capacity(
    source: str,
    sizes: dict[str, int],
    names: tuple[str, ...],
    studies: int,
    plan: Plan | None,
    links: Sequence[Link],
    context_sizes: Sequence[int] | None = None,
) -> dict[str, object]:
    linked = tuple(link.key for link in links)
    rules = validate_conditions(names, source)
    native = min((rule.frame for rule in rules), key=frames(source).__getitem__, default="base")
    clocks = plan.clocks(source, names) if plan else (native,)
    horizons = plan.horizons if plan else DEFAULT_HORIZONS
    family = (
        plan.family(source, names, len(sizes), studies, linked)
        if plan
        else study_family(names, horizons, studies)
    )
    required = minimum_blocks(family)
    controls = len(contrasts(names + linked)) if names else 1
    contexts = []
    if context_sizes is not None:
        for link, count in zip(links, context_sizes, strict=True):
            minimum_context = context_minimum(link, controls, required)
            contexts.append(
                dict(
                    instrument=link.instrument,
                    timeframe=link.unit,
                    bars=count,
                    minimum_bars=minimum_context,
                    additional_bars=max(0, minimum_context - count),
                )
            )
    enough_context = all(row["additional_bars"] == 0 for row in contexts)
    rows = []
    for clock in clocks:
        if plan:
            block, gap = frame_limits(source, names, clock, horizons, links)
        else:
            block, gap = matching_limits(source, rules, native_block(source))
        for symbol, size in sizes.items():
            # Validation is the smaller partition. Every required test must pass there.
            bars = size - size * 7 // 10 if plan else size
            full, tail = divmod(bars, block)
            for horizon in horizons:
                width = 2 * horizon + gap + 4 + controls - 1
                blocks = full * int(block >= width) + int(tail >= width)
                pairs = full * (block // width) + tail // width
                minimum = minimum_history(block, width, required, plan is not None)
                review_minimum = (
                    minimum_history(block, width, (required - 1) * GROUP_WIDTH + 1, True)
                    if plan
                    else None
                )
                rows.append(
                    dict(
                        instrument=symbol,
                        frame=clock,
                        horizon=horizon,
                        bars=bars,
                        block=block,
                        embargo=gap,
                        minimum_bars=minimum,
                        additional_bars=None if minimum is None else max(0, minimum - size),
                        review_additional_bars=(
                            None if review_minimum is None else max(0, review_minimum - size)
                        ),
                        max_pairs=pairs,
                        max_blocks=blocks,
                        max_groups=(blocks + GROUP_WIDTH - 1) // GROUP_WIDTH if plan else None,
                        best_adjusted_p=min(1.0, family * 2.0 ** (1 - blocks)),
                        feasible=enough_context and blocks >= required and pairs >= MIN_PAIRS,
                        review_feasible=(enough_context and size >= review_minimum)
                        if review_minimum is not None
                        else False,
                    )
                )
    return dict(
        family_size=family,
        minimum_blocks=required,
        minimum_pairs=MIN_PAIRS,
        partition="validation" if plan else "full",
        checks=rows,
        contexts=contexts,
    )
