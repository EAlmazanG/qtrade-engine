from hashlib import sha256

import sqlalchemy as sa

from alembic import op

revision = "20261222_08"
down_revision = "20261220_07"
branch_labels = None
depends_on = None

SPOT = [
    ["0", 40, 80],
    ["2.5K", 30, 60],
    ["10K", 22, 38],
    ["25K", 20, 35],
    ["50K", 15, 30],
    ["100K", 12, 25],
    ["250K", 10, 22],
    ["500K", 8, 20],
    ["1M", 6, 18],
    ["2.5M", 4, 15],
    ["5M", 2, 12],
    ["10M", 0, 10],
    ["50M", 0, 9],
    ["100M", 0, 8],
    ["250M", 0, 7],
    ["400M", 0, 6],
    ["500M", 0, 5],
]
EQUITY = [
    ["IBKR Pro · Fixed", "0.005", "1"],
    ["IBKR Pro · Tiered ≤ 300K", "0.0035", "0.35"],
    ["IBKR Pro · Tiered > 300K", "0.002", "0.35"],
    ["IBKR Pro · Tiered > 3M", "0.0015", "0.35"],
    ["IBKR Pro · Tiered > 20M", "0.001", "0.35"],
    ["IBKR Pro · Tiered > 100M", "0.0005", "0.35"],
    ["Alpaca · Individual Cash API", "0", "0"],
]


def upgrade() -> None:
    table = op.create_table(
        "research_fee_profiles",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("market", sa.String(12), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("costs", sa.JSON(), nullable=False),
        sa.Column("source", sa.String(200), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.UniqueConstraint("market", "source", "name"),
    )
    rows: list[dict[str, object]] = []

    def add(market: str, name: str, source: str, costs: dict[str, str]) -> None:
        key = sha256(f"fees-v1/{market}/{name}".encode()).hexdigest()
        rows.append(
            dict(id=key, market=market, name=name, source=source, costs=costs, position=len(rows))
        )

    for market in ("spot-EUR", "spot-USD"):
        for i, side in enumerate(("Taker", "Maker")):
            for volume, maker, taker in SPOT:
                rate = maker if i else taker
                add(
                    market,
                    f"Kraken Pro · {side} · ${volume}+ · {int(rate) / 100:g}%",
                    "https://www.kraken.com/pro/fees",
                    {"commission_bps": str(rate), "minimum_fee": "0"},
                )
    for name, price, minimum in EQUITY:
        source = (
            "https://alpaca.markets/support/commission-clearing-fees"
            if name.startswith("Alpaca")
            else "https://www.interactivebrokers.com/en/pricing/commissions-stocks.php"
        )
        add(
            "us",
            name,
            source,
            dict(
                commission_bps="0",
                minimum_fee=minimum,
                commission_per_share=price,
                maximum_fee_bps="100",
                sell_assessment_bps="0.206",
                sell_assessment_per_share="0.000195",
                maximum_sell_share_assessment="9.79",
            ),
        )
    op.bulk_insert(table, rows)


def downgrade() -> None:
    op.drop_table("research_fee_profiles")
