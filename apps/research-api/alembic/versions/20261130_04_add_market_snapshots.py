import sqlalchemy as sa

from alembic import op

revision = "20261130_04"
down_revision = "20261130_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("research_datasets") as batch:
        batch.alter_column("payload", existing_type=sa.LargeBinary(), nullable=True)

    op.create_table("catalog_assets", sa.Column("code", sa.String(16), primary_key=True))
    op.create_table(
        "catalog_instruments",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "base_asset", sa.String(16), sa.ForeignKey("catalog_assets.code"), nullable=False
        ),
        sa.Column(
            "quote_asset", sa.String(16), sa.ForeignKey("catalog_assets.code"), nullable=False
        ),
        sa.Column("kind", sa.String(16), nullable=False),
    )
    op.create_table(
        "catalog_venue_instruments",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "instrument_id", sa.String(64), sa.ForeignKey("catalog_instruments.id"), nullable=False
        ),
        sa.Column("venue", sa.String(16), nullable=False),
        sa.Column("symbol", sa.String(32), nullable=False),
    )
    op.create_table(
        "catalog_trading_rules",
        sa.Column(
            "venue_instrument_id",
            sa.String(64),
            sa.ForeignKey("catalog_venue_instruments.id"),
            primary_key=True,
        ),
        sa.Column("observed_at", sa.String(40), primary_key=True),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("tick_size", sa.String(), nullable=False),
        sa.Column("lot_decimals", sa.Integer(), nullable=False),
        sa.Column("min_quantity", sa.String(), nullable=False),
        sa.Column("min_notional", sa.String(), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
    )
    op.create_table(
        "research_dataset_snapshots",
        sa.Column(
            "dataset_id", sa.String(64), sa.ForeignKey("research_datasets.id"), primary_key=True
        ),
        sa.Column(
            "venue_instrument_id",
            sa.String(64),
            sa.ForeignKey("catalog_venue_instruments.id"),
            nullable=False,
        ),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("parquet_sha256", sa.String(64), nullable=False),
        sa.Column("interval_minutes", sa.Integer(), nullable=False),
        sa.Column("availability_policy", sa.String(32), nullable=False),
        sa.Column("skipped_open_candles", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT 1 FROM research_dataset_snapshots LIMIT 1")):
        raise RuntimeError("Restore the pre-migration research backup before downgrading")
    op.drop_table("research_dataset_snapshots")
    op.drop_table("catalog_trading_rules")
    op.drop_table("catalog_venue_instruments")
    op.drop_table("catalog_instruments")
    op.drop_table("catalog_assets")
    with op.batch_alter_table("research_datasets") as batch:
        batch.alter_column("payload", existing_type=sa.LargeBinary(), nullable=False)
