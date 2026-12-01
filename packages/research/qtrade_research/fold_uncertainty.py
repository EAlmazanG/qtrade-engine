from decimal import Context, Decimal, localcontext
from random import Random

from qtrade_research.experiment import digest

DRAWS = 4_000
SEED = 1
BLOCK_LENGTHS = (2, 3)
MINIMUM_FOLDS = 12


def diagnose_folds(report: object, scenario: str) -> dict[str, object]:
    data = _object(report)
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValueError("Expected an experiment report with schema version 1")
    identity = _object(data.get("identity"))
    if digest(identity) != data.get("experiment_id"):
        raise ValueError("Experiment identity does not match the report")
    specification = _object(identity.get("specification"))
    stress = specification.get("stress")
    if not isinstance(stress, list) or scenario not in {
        "base",
        *(_object(item).get("name") for item in stress),
    }:
        raise ValueError("Scenario is not part of the experiment")
    folds = data.get("folds")
    if not isinstance(folds, list) or not folds:
        raise ValueError("Expected walk-forward folds in the report")

    differences: list[Decimal] = []
    previous_stop = None
    expected_width = _object(specification.get("windows")).get("test_bars")
    with localcontext(Context(prec=34)):
        for item in folds:
            fold = _object(item)
            window = _object(_object(fold.get("window")).get("validation"))
            start, stop = window.get("start"), window.get("stop")
            if (
                type(start) is not int
                or type(stop) is not int
                or start < 0
                or stop <= start
                or stop - start != expected_width
                or (previous_stop is not None and start != previous_stop)
            ):
                raise ValueError("Validation folds must be equally sized and contiguous")
            previous_stop = stop
            pair = _paired_difference(fold, scenario)
            if pair is not None:
                differences.append(pair)

        complete = len(differences) == len(folds)
        if not complete:
            reason = "incomplete_paired_folds"
        elif len(folds) < MINIMUM_FOLDS:
            reason = "insufficient_folds"
        else:
            reason = None
        return {
            "schema_version": 1,
            "method": "paired-moving-block-bootstrap-v1",
            "experiment_id": data["experiment_id"],
            "source_report_sha256": digest(data),
            "scenario": scenario,
            "fold_count": len(folds),
            "paired_fold_count": len(differences),
            "positive_excess_folds": sum(value > 0 for value in differences) if complete else None,
            "mean_net_excess_return": sum(differences) / len(folds) if complete else None,
            "interval_unavailable_reason": reason,
            "resamples": DRAWS,
            "seed": SEED,
            "intervals": [_interval(differences, length) for length in BLOCK_LENGTHS]
            if reason is None
            else [],
        }


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError("Expected an object in the experiment report")
    return value


def _paired_difference(fold: dict[str, object], scenario: str) -> Decimal | None:
    comparisons = fold.get("validation")
    if not isinstance(comparisons, list):
        raise ValueError("Expected validation comparisons in each fold")
    matching = [item for item in map(_object, comparisons) if item.get("scenario") == scenario]
    if not matching:
        return None
    if len(matching) != 1:
        raise ValueError("Expected one comparison per scenario in each fold")
    comparison = matching[0]
    strategy = _object(comparison.get("strategy"))
    benchmark = _object(comparison.get("benchmark"))
    if strategy.get("status") != "completed" or benchmark.get("status") != "completed":
        return None
    return _net_return(strategy) - _net_return(benchmark)


def _net_return(trial: dict[str, object]) -> Decimal:
    value = _object(trial.get("metrics")).get("net_return")
    if isinstance(value, str):
        result = Decimal(value)
        if result.is_finite() and result >= -1:
            return result
    raise ValueError("Expected a finite net return in each completed trial")


def _interval(values: list[Decimal], length: int) -> dict[str, object]:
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
