import csv
import json
import sqlite3
import sys
from datetime import datetime
from decimal import Decimal, DecimalException
from pathlib import Path

from qtrade_research.__main__ import BacktestArguments
from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    encode_json,
)
from qtrade_research.evaluation_ledger import record_evaluation, reserve_final
from qtrade_research.experiment import run_experiment
from qtrade_research.experiment_batch import run_prepared_batch
from qtrade_research.experiment_client import queue_request
from qtrade_research.experiment_spec import Budget, parse_experiment
from qtrade_research.fixed_grid import compare_fixed_grid
from qtrade_research.fold_uncertainty import diagnose_folds
from qtrade_research.holdout import evaluate_final, freeze_candidate


def main() -> int:
    parser = BacktestArguments(description="Run and audit a local walk-forward experiment.")
    commands = parser.add_subparsers(dest="command", required=True)
    batch = commands.add_parser("run", help="Run a development-only experiment")
    prepared = commands.add_parser("run-batch", help="Run a prepared Kraken development archive")
    prepared.add_argument("--archive", required=True, type=Path)
    prepared.add_argument("--max-replays", required=True, type=int)
    prepared.add_argument("--max-bar-work", required=True, type=int)
    prepared.add_argument("--pattern-archive", type=Path)
    prepared.add_argument("--segment-notional")
    prepared.add_argument("--minimum-retained-coverage", metavar="RATIO")
    sensitivity = commands.add_parser("sensitivity", help="Replay fixed development grid settings")
    sensitivity.add_argument("--report", type=Path, required=True)
    sensitivity.add_argument("--scenario", default="base")
    sensitivity.add_argument("--joint-diagnostic", action="store_true")
    sensitivity.add_argument(
        "--window-notional", help="Quote currency amount per validation window"
    )
    for command in (batch, prepared):
        command.add_argument(
            "--workers",
            type=int,
            choices=range(5),
            default=0,
            help="Process cap, 0 for automatic scheduling",
        )
    for command in (batch, prepared, sensitivity):
        command.add_argument("--instrument", required=True)
        command.add_argument("--config", type=Path, required=True)
    freeze = commands.add_parser("freeze", help="Freeze a qualified candidate from a report")
    freeze.add_argument("--report", type=Path, required=True)
    freeze.add_argument("--research-data", type=Path, help="Original development dataset")
    freeze.add_argument(
        "--research-config", type=Path, help="Replay and verify the completed report"
    )
    diagnose = commands.add_parser("diagnose", help="Estimate paired walk-forward uncertainty")
    diagnose.add_argument("--report", type=Path, required=True)
    diagnose.add_argument("--scenario", default="base")
    diagnose.add_argument(
        "--searches",
        type=int,
        default=1,
        help="Number of development studies compared, including discarded studies",
    )
    evaluate = commands.add_parser("evaluate", help="Run a fixed candidate on the final sample")
    reserve = commands.add_parser("reserve-final", help="Reserve exact final sample bounds")
    reserve.add_argument("--start", required=True)
    reserve.add_argument("--end", required=True)
    for command in (reserve, evaluate):
        command.add_argument("--candidate", type=Path, required=True)
        command.add_argument("--ledger", type=Path, required=True)
    for command in (batch, sensitivity, evaluate):
        command.add_argument("--data", type=Path, required=True)
    for command in (batch, sensitivity, evaluate, reserve):
        command.add_argument(
            "--source-format",
            choices=(
                "kraken-ohlcvt",
                "kraken-ohlc-rest",
                EQUITY_FORMAT,
                EQUITY_SERIES_FORMAT,
                EQUITY_DAILY_FORMAT,
            ),
            required=True,
        )
    queue = commands.add_parser("queue", help="Manage jobs on the loopback research API")
    queue.add_argument("--port", type=int, default=8000)
    actions = queue.add_subparsers(dest="action", required=True)
    submit = actions.add_parser("submit")
    submit.add_argument("--dataset-id", required=True)
    submit.add_argument("--config", type=Path, required=True)
    actions.add_parser("list")
    for action in ("status", "report", "cancel", "retry"):
        actions.add_parser(action).add_argument("--id", required=True)
    args = parser.parse_args()
    try:
        if args.command == "run":
            spec = parse_experiment(json.loads(args.config.read_bytes()))
            output: object = run_experiment(
                args.data.read_bytes(),
                args.instrument,
                args.source_format,
                spec,
                workers=args.workers,
            )
        elif args.command == "freeze":
            output = freeze_candidate(
                json.loads(args.report.read_bytes()),
                research_data=args.research_data.read_bytes() if args.research_data else None,
                research_spec=parse_experiment(json.loads(args.research_config.read_bytes()))
                if args.research_config
                else None,
            )
        elif args.command == "run-batch":
            output = run_prepared_batch(
                args.archive.read_bytes(),
                args.instrument,
                parse_experiment(json.loads(args.config.read_bytes())),
                Budget(args.max_replays, args.max_bar_work),
                workers=args.workers,
                pattern_archive=args.pattern_archive.read_bytes() if args.pattern_archive else None,
                segment_notional=Decimal(args.segment_notional)
                if args.segment_notional is not None
                else None,
                minimum_retained_coverage=Decimal(args.minimum_retained_coverage)
                if args.minimum_retained_coverage is not None
                else None,
            )
        elif args.command == "diagnose":
            output = diagnose_folds(
                json.loads(args.report.read_bytes()), args.scenario, searches=args.searches
            )
        elif args.command == "sensitivity":
            output = compare_fixed_grid(
                args.data.read_bytes(),
                args.instrument,
                args.source_format,
                parse_experiment(json.loads(args.config.read_bytes())),
                json.loads(args.report.read_bytes()),
                args.scenario,
                window_notional=Decimal(args.window_notional)
                if args.window_notional is not None
                else None,
                joint_diagnostic=args.joint_diagnostic,
            )
        elif args.command == "reserve-final":
            output = reserve_final(
                args.ledger,
                json.loads(args.candidate.read_bytes()),
                args.source_format,
                datetime.fromisoformat(args.start),
                datetime.fromisoformat(args.end),
            )
        elif args.command == "evaluate":
            output = evaluate_final(
                args.data.read_bytes(), args.source_format, json.loads(args.candidate.read_bytes())
            )
            print(record_evaluation(args.ledger, output))
            return 0
        else:
            payload = None
            if args.action == "submit":
                payload = encode_json(
                    {
                        "dataset_id": args.dataset_id,
                        "configuration": json.loads(args.config.read_bytes()),
                    }
                ).encode()
            body = queue_request(args.port, args.action, getattr(args, "id", None), payload)
            sys.stdout.buffer.write(body + b"\n")
            return 0
    except (
        ValueError,
        OSError,
        DecimalException,
        csv.Error,
        KeyError,
        TypeError,
        sqlite3.Error,
    ) as error:
        print(
            encode_json({"code": "invalid_experiment_input", "error": str(error)}), file=sys.stderr
        )
        return 2
    print(encode_json(output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
