from bisect import bisect_left
from decimal import Decimal
from random import Random
from typing import TypedDict

DRAWS = 4_000
SEED = 1
BLOCK_LENGTHS = (2, 3)
MINIMUM_FOLDS = 12


class BlockInterval(TypedDict):
    block_length: int
    lower_95: Decimal
    upper_95: Decimal


def paired_intervals(values: list[Decimal]) -> list[BlockInterval]:
    return [_interval(values, length) for length in BLOCK_LENGTHS]


def _interval(values: list[Decimal], length: int) -> BlockInterval:
    whole_blocks, tail = divmod(len(values), length)
    starts = range(len(values) - length + 1)
    zero = Decimal(0)
    sums = [sum(values[start : start + length], zero) for start in starts]
    tail_sums = [sum(values[start : start + tail], zero) for start in starts]
    random = Random(SEED)
    means = []
    for _ in range(DRAWS):
        total = sum((random.choice(sums) for _ in range(whole_blocks)), zero)
        if tail:
            total += random.choice(tail_sums)
        means.append(total / len(values))
    means.sort()
    return {
        "block_length": length,
        "lower_95": means[DRAWS // 40 - 1],
        "upper_95": means[DRAWS * 39 // 40 - 1],
    }


def grid_excess_test(rows: list[list[Decimal]]) -> dict[str, object]:
    fold_count = len(rows)
    columns = tuple(zip(*rows, strict=True))
    means = [sum(column) / fold_count for column in columns]
    observed = max(means)
    centered = [
        tuple(value - mean for value in column) for column, mean in zip(columns, means, strict=True)
    ]
    return {
        "best_mean_net_excess_return": observed,
        "mean_net_excess_returns": means,
        "resamples": DRAWS,
        "seed": SEED,
        "tests": [_joint_tail(centered, means, length) for length in BLOCK_LENGTHS],
    }


class JointTest(TypedDict):
    block_length: int
    p_value: Decimal
    adjusted_p_values: list[Decimal]


def _joint_tail(
    centered: list[tuple[Decimal, ...]], means: list[Decimal], length: int
) -> JointTest:
    count = len(centered[0])
    block_count, tail = divmod(count, length)
    start_count = count - length + 1
    block_sums = [
        [sum(column[start : start + length]) for start in range(start_count)] for column in centered
    ]
    tails = [
        [sum(column[start : start + tail]) for start in range(start_count)] for column in centered
    ]
    random = Random(SEED)
    maxima = []
    for _ in range(DRAWS):
        starts = [random.randrange(start_count) for _ in range(block_count)]
        tail_start = random.randrange(start_count) if tail else None
        maximum = max(
            sum(block[start] for start in starts)
            + (tail_block[tail_start] if tail_start is not None else 0)
            for block, tail_block in zip(block_sums, tails, strict=True)
        )
        maxima.append(maximum)
    maxima.sort()
    adjusted = [
        Decimal(DRAWS + 1 - bisect_left(maxima, mean * count)) / (DRAWS + 1) for mean in means
    ]
    return {"block_length": length, "p_value": min(adjusted), "adjusted_p_values": adjusted}


def excess_p_value(values: list[Decimal]) -> Decimal:
    mean = sum(values, Decimal(0)) / len(values)
    centered = [tuple(value - mean for value in values)]
    return max(_joint_tail(centered, [mean], length)["p_value"] for length in BLOCK_LENGTHS)
