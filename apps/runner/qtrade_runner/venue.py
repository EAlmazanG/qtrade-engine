from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Literal

from qtrade_runner.store import connect

Side = Literal["buy", "sell"]


@dataclass(frozen=True)
class Order:
    id: str
    side: Side
    quantity: Decimal
    price: Decimal
    fee: Decimal
    event_at: str


@dataclass(frozen=True)
class Outcome:
    status: str
    cash: Decimal
    quantity: Decimal


class PaperVenue:
    def __init__(self, path: Path, cash: Decimal) -> None:
        self.path = path
        with connect(path) as database, database:
            database.execute("""CREATE TABLE IF NOT EXISTS paper_account (
                id INTEGER PRIMARY KEY CHECK(id = 1), cash TEXT NOT NULL, quantity TEXT NOT NULL
            )""")
            database.execute("""CREATE TABLE IF NOT EXISTS paper_fills (
                id TEXT PRIMARY KEY, status TEXT NOT NULL,
                cash TEXT NOT NULL, quantity TEXT NOT NULL
            )""")
            database.execute("INSERT OR IGNORE INTO paper_account VALUES (1,?,'0')", (str(cash),))

    def balance(self) -> tuple[Decimal, Decimal]:
        with connect(self.path) as database:
            account = database.execute(
                "SELECT cash,quantity FROM paper_account WHERE id=1"
            ).fetchone()
        return Decimal(account["cash"]), Decimal(account["quantity"])

    def lookup(self, order_id: str) -> Outcome | None:
        with connect(self.path) as database:
            row = database.execute("SELECT * FROM paper_fills WHERE id=?", (order_id,)).fetchone()
        return (
            None
            if row is None
            else Outcome(row["status"], Decimal(row["cash"]), Decimal(row["quantity"]))
        )

    def submit(self, order: Order) -> Outcome:
        with connect(self.path) as database, database:
            database.execute("BEGIN IMMEDIATE")
            existing = database.execute(
                "SELECT * FROM paper_fills WHERE id=?", (order.id,)
            ).fetchone()
            if existing:
                return Outcome(
                    existing["status"], Decimal(existing["cash"]), Decimal(existing["quantity"])
                )
            account = database.execute("SELECT * FROM paper_account WHERE id=1").fetchone()
            cash, quantity = Decimal(account["cash"]), Decimal(account["quantity"])
            direction = 1 if order.side == "buy" else -1
            next_cash = cash - direction * order.quantity * order.price - order.fee
            next_quantity = quantity + direction * order.quantity
            status = "filled" if next_cash >= 0 and next_quantity >= 0 else "rejected"
            if status == "filled":
                cash, quantity = next_cash, next_quantity
                database.execute(
                    "UPDATE paper_account SET cash=?,quantity=? WHERE id=1",
                    (str(cash), str(quantity)),
                )
            database.execute(
                "INSERT INTO paper_fills VALUES (?,?,?,?)",
                (order.id, status, str(cash), str(quantity)),
            )
            return Outcome(status, cash, quantity)
