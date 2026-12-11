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
