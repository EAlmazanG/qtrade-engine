import json
import subprocess
import sys
from dataclasses import asdict, replace
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from qtrade_adapters.kraken import load_hourly
from qtrade_engine.backtest import (
    AssessedShareCosts,
    CloseThreshold,
    DrawdownTracker,
    ExecutionCosts,
    run_backtest,
)
from qtrade_engine.reference import Bar, replay
from qtrade_research.backtest import (
    encode_json,
    parse_parameters,
    run_historical,
    terminal_valuation,
    validate_parameters,
)
from qtrade_research.strategy_schema import (
    STRATEGIES,
    strategy_catalog,
    strategy_for_protocol,
    warmup_bars,
)

FIXTURES = Path(__file__).parent / "fixtures"
CONFIG = FIXTURES / "hourly-backtest-config.json"
ARCHIVE = FIXTURES / "hourly-backtest.csv"
REST_ROWS = [
    [1767258000, "95", "102", "94", "101", "100", "10", 1],
    [1767261600, "103", "105", "98", "99", "100", "20", 2],
    [1767265200, "98", "106", "97", "105", "100", "30", 3],
    [1767268800, "105", "500", "104", "500", "106", "40", 4],
]


def snapshot(pair: str = "XXBTZEUR") -> bytes:
    return json.dumps({"error": [], "result": {pair: REST_ROWS, "last": 1767265200}}).encode()


class HistoricalAdapterTest(TestCase):
    def test_rest_drops_open_bar_and_matches_archive(self) -> None:
        archive = load_hourly(ARCHIVE.read_bytes(), "BTC/EUR", "kraken-ohlcvt")
        rest = load_hourly(snapshot(), "BTC/EUR", "kraken-ohlc-rest")
        self.assertEqual(archive.candles, rest.candles)
        self.assertEqual(archive.skipped_open_candles, 0)
        self.assertEqual(rest.skipped_open_candles, 1)

    def test_open_no_trade_hour_is_excluded_but_closed_empty_hour_is_refused(self) -> None:
        payload = json.loads(snapshot())
        rows = payload["result"]["XXBTZEUR"]
        rows[-1][-2:] = ["0", 0]
        self.assertEqual(
            len(load_hourly(json.dumps(payload).encode(), "BTC/EUR", "kraken-ohlc-rest").candles), 3
        )
        rows[-2][-2:] = ["0", 0]
        with self.assertRaisesRegex(ValueError, "No observed trades"):
            load_hourly(json.dumps(payload).encode(), "BTC/EUR", "kraken-ohlc-rest")
        first = ARCHIVE.read_bytes().splitlines()[0]
        with self.assertRaisesRegex(ValueError, "No observed trades"):
            load_hourly(first.rsplit(b",", 2)[0] + b",0,0", "BTC/EUR", "kraken-ohlcvt")

    def test_wrong_pair_or_failed_response_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "does not match"):
            load_hourly(snapshot("XETHZEUR"), "BTC/EUR", "kraken-ohlc-rest")
        with self.assertRaisesRegex(ValueError, "unsuccessful"):
            load_hourly(b'{"error": ["failure"]}', "BTC/EUR", "kraken-ohlc-rest")
        with self.assertRaisesRegex(ValueError, "cursor"):
            load_hourly(
                snapshot().replace(b'"last": 1767265200', b'"last": -1'),
                "BTC/EUR",
                "kraken-ohlc-rest",
            )

    def test_data_quality_errors_are_reported(self) -> None:
        first, second, third = ARCHIVE.read_bytes().splitlines()
        cases = (
            (first + b"\n" + third, "Missing hourly candle"),
            (first + b"\n" + first, "Duplicate or out-of-order"),
            (second + b"\n" + first, "Duplicate or out-of-order"),
            (first.replace(b",102,", b",97,"), "between the low and high"),
            (first.replace(b"1767258000", b"1767258001"), "UTC hour boundary"),
            (first.rsplit(b",", 1)[0], "Unexpected OHLC row"),
        )
        for raw, error in cases:
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                load_hourly(raw, "BTC/EUR", "kraken-ohlcvt")


class StrategyRegistryTest(TestCase):
    def test_catalog_defaults_start_the_registered_strategy(self) -> None:
        items = strategy_catalog()
        self.assertEqual([item["id"] for item in items], list(STRATEGIES))
        for item in items:
            with self.subTest(strategy=item["id"]):
                payload = {"costs": {}}
                for field in item["fields"]:
                    path = field["path"]
                    if path.startswith("costs."):
                        payload["costs"][path.split(".")[1]] = field["default"]
                    else:
                        payload[path] = field["default"]
                parameters = validate_parameters(payload, item["id"])
                strategy = parameters.start_strategy()
                self.assertEqual(strategy.identifier, item["id"])
                self.assertEqual(strategy.version, item["version"])
                self.assertEqual(
                    warmup_bars(parameters.strategy), int(payload.get("slow_period", "1")) - 1
                )
                for protocol in item["protocols"].values():
                    self.assertIs(strategy_for_protocol(protocol), STRATEGIES[item["id"]])

    def test_unknown_strategy_and_protocol_never_fall_back_to_threshold(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unknown strategy"):
            parse_parameters(CONFIG.read_bytes(), "unsupported")
        with self.assertRaisesRegex(ValueError, "Unsupported experiment protocol"):
            strategy_for_protocol("unknown-v1")


class BacktestTest(TestCase):
    def test_drawdown_matches_full_scan_through_recoveries_and_new_peaks(self) -> None:
        peak = Decimal(100)
        worst = Decimal(0)
        tracker = DrawdownTracker(peak)
        for equity in map(Decimal, (100, 91, 94, 91, 100, 97, 105, 104, 89, 107, 101, 80)):
            peak = max(peak, equity)
            worst = max(worst, (peak - equity) / peak)
            tracker.observe(equity)
            self.assertEqual(tracker.maximum, worst)

    def test_terminal_estimate_never_books_a_sale(self) -> None:
        config = json.loads(CONFIG.read_bytes())
        config["threshold"] = "1"
        report = run_historical(
            ARCHIVE.read_bytes(),
            "BTC/EUR",
            "kraken-ohlcvt",
            parse_parameters(json.dumps(config).encode()),
        )
        self.assertEqual(len(report.result.fills), 1)
        self.assertEqual(report.terminal.closed_trades, 0)
        self.assertEqual(report.terminal.quantity, 2)
        self.assertEqual(report.terminal.mark, 105)
        self.assertEqual(report.terminal.exit_cost, Decimal("3.1395"))
        self.assertEqual(report.terminal.liquidation_return, Decimal("-0.0022398"))
        self.assertEqual(report.result.net_return, Decimal("0.0008997"))

    def test_exit_assessments_and_unavailable_cash(self) -> None:
        parameters = parse_parameters(CONFIG.read_bytes())
        result = run_historical(ARCHIVE.read_bytes(), "BTC/EUR", "kraken-ohlcvt", parameters).result
        position = replace(result, quantity=Decimal(2), cash=Decimal(0), net_pnl=Decimal(5))
        costs = AssessedShareCosts(
            *map(Decimal, ("0", "1", "0", "0", "0.1", "100", "10", "0.02", "0.03"))
        )
        valuation = terminal_valuation(position, Decimal(100), replace(parameters, costs=costs))
        self.assertEqual(valuation.exit_cost, Decimal("1.23"))
        self.assertEqual(valuation.liquidation_return, Decimal("0.00377"))
        self.assertIsNone(
            terminal_valuation(position, Decimal("0.1"), parameters).liquidation_return
        )

    def test_direct_encoding_preserves_report_and_window_bytes(self) -> None:
        from qtrade_research.experiment import Window, candle_window, digest

        archive = ARCHIVE.read_bytes()
        report = run_historical(
            archive, "BTC/EUR", "kraken-ohlcvt", parse_parameters(CONFIG.read_bytes())
        )
        self.assertEqual(report.terminal.closed_trades, 1)
        self.assertEqual(report.terminal.exit_cost, 0)
        self.assertEqual(report.terminal.liquidation_return, report.result.net_return)
        self.assertEqual(encode_json(report), encode_json(asdict(report)))
        bars = load_hourly(archive, "BTC/EUR", "kraken-ohlcvt").candles
        reference = digest(
            {"warmup": [asdict(bars[0])], "scored": [asdict(bar) for bar in bars[1:]]}
        )
        self.assertEqual(candle_window(bars, Window(1, len(bars), 0)).fingerprint, reference)

    def test_window_hash_keeps_exact_json_across_chunk_boundaries(self) -> None:
        from qtrade_research.experiment import Window, candle_window, digest

        bars = load_hourly(ARCHIVE.read_bytes(), "BTC/EUR", "kraken-ohlcvt").candles * 1400
        reference = digest(
            {
                "warmup": [asdict(bar) for bar in bars[:2048]],
                "scored": [asdict(bar) for bar in bars[2048:]],
            }
        )
        self.assertEqual(candle_window(bars, Window(2048, len(bars), 0)).fingerprint, reference)

    def test_ledger_costs_and_drawdown_match_manual_calculation(self) -> None:
        result = run_historical(
            ARCHIVE.read_bytes(),
            "BTC/EUR",
            "kraken-ohlcvt",
            parse_parameters(CONFIG.read_bytes()),
        ).result
        self.assertEqual(len(result.fills), 2)
        buy, sell = result.fills
        self.assertEqual((buy.price, buy.commission), (Decimal("104.03"), Decimal("1.0403")))
        self.assertEqual((sell.price, sell.commission), (Decimal("97.02"), Decimal("1")))
        self.assertEqual(buy.filled_at, result.equity_curve[0].closed_at)
        self.assertEqual(sell.filled_at, result.equity_curve[1].closed_at)
        self.assertEqual(buy.cash_after, Decimal("790.8997"))
        self.assertEqual(sell.quantity_after, 0)
        self.assertEqual(result.cash, Decimal("983.9397"))
        self.assertEqual(result.gross_pnl, Decimal("-10"))
        self.assertEqual(result.net_pnl, Decimal("-16.0603"))
        self.assertEqual(result.total_cost, Decimal("6.0603"))
        self.assertEqual(result.net_return, Decimal("-0.0160603"))
        self.assertEqual(result.max_drawdown, Decimal("0.0160603"))
        self.assertEqual(result.pending_signal, result.signals[-1])

    def test_future_candle_changes_cannot_change_previous_signal_or_fill(self) -> None:
        raw = ARCHIVE.read_bytes()
        parameters = parse_parameters(CONFIG.read_bytes())
        original = run_historical(raw, "BTC/EUR", "kraken-ohlcvt", parameters)
        changed = run_historical(
            raw.replace(b",98,106,97,105,", b",99,107,98,106,"),
            "BTC/EUR",
            "kraken-ohlcvt",
            parameters,
        )
        self.assertEqual(original.result.fills[0], changed.result.fills[0])
        self.assertEqual(original.result.signals[:2], changed.result.signals[:2])
        self.assertNotEqual(original.result.net_pnl, changed.result.net_pnl)
        self.assertNotEqual(original.run_id, changed.run_id)

    def test_fixed_fee_result_matches_synthetic_reference(self) -> None:
        candles = load_hourly(ARCHIVE.read_bytes(), "BTC/EUR", "kraken-ohlcvt").candles
        cash = Decimal(1000)
        threshold = Decimal(100)
        fee = Decimal(1)
        oracle = replay(
            [Bar(c.opened_at, c.closed_at, c.opening, c.closing) for c in candles],
            initial_cash=cash,
            threshold=threshold,
            fee=fee,
        )
        result = run_backtest(
            candles,
            CloseThreshold(threshold),
            ExecutionCosts(Decimal(0), fee, Decimal(0), Decimal(0)),
            initial_cash=cash,
            order_quantity=Decimal(1),
        )
        self.assertEqual(
            [
                (fill.filled_at, fill.price, fill.commission, fill.cash_after)
                for fill in result.fills
            ],
            [(fill.filled_at, fill.price, fill.fee, fill.cash_after) for fill in oracle.fills],
        )
        self.assertEqual(result.cash, oracle.cash)
        self.assertEqual(result.equity_curve[-1].net_equity, oracle.equity)

    def test_unaffordable_order_is_rejected_and_open_trade_is_marked(self) -> None:
        candles = load_hourly(ARCHIVE.read_bytes(), "BTC/EUR", "kraken-ohlcvt").candles
        costs = ExecutionCosts(Decimal(0), Decimal(1), Decimal(0), Decimal(0))
        strategy = CloseThreshold(Decimal(100))
        result = run_backtest(
            candles, strategy, costs, initial_cash=Decimal(100), order_quantity=Decimal(1)
        )
        self.assertEqual(result.fills, ())
        self.assertEqual(result.rejections[0].reason, "insufficient_cash")
        self.assertEqual(result.cash, 100)
        at_end = run_backtest(
            candles[:2], strategy, costs, initial_cash=Decimal(1000), order_quantity=Decimal(1)
        )
        self.assertEqual(at_end.quantity, 1)
        self.assertEqual(at_end.net_pnl, -5)
        self.assertEqual(at_end.gross_pnl, -4)

    def test_cli_is_reproducible_and_reports_invalid_config(self) -> None:
        command = [
            sys.executable,
            "-m",
            "qtrade_research",
            "--instrument",
            "BTC/EUR",
            "--source-format",
            "kraken-ohlcvt",
            "--data",
            str(ARCHIVE),
            "--config",
        ]
        first = subprocess.run([*command, str(CONFIG)], check=True, capture_output=True)
        second = subprocess.run([*command, str(CONFIG)], check=True, capture_output=True)
        self.assertEqual(first.stdout, second.stdout)
        report = json.loads(first.stdout)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(len(report["run_id"]), 64)
        self.assertEqual(report["manifest"]["instrument"], "BTC/EUR")
        with TemporaryDirectory() as tmp:
            invalid = Path(tmp) / "invalid.json"
            valid = json.loads(CONFIG.read_bytes())
            invalid.write_text(json.dumps({**valid, "initial_cash": True}))
            failure = subprocess.run([*command, str(invalid)], check=False, capture_output=True)
        self.assertEqual(failure.returncode, 2)
        self.assertEqual(failure.stdout, b"")
        self.assertEqual(json.loads(failure.stderr)["code"], "invalid_backtest_input")

    def test_cli_invalid_arguments_are_machine_readable(self) -> None:
        failure = subprocess.run(
            [sys.executable, "-m", "qtrade_research", "--instrument", "USD/EUR"],
            check=False,
            capture_output=True,
        )
        self.assertEqual(failure.returncode, 2)
        self.assertEqual(json.loads(failure.stderr)["code"], "invalid_arguments")
