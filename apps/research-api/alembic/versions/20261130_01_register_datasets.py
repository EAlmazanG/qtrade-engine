import sqlalchemy as sa

from alembic import op

revision = "20261130_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_datasets",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("instrument", sa.String(16), nullable=False),
        sa.Column("source_format", sa.String(24), nullable=False),
        sa.Column("candle_count", sa.Integer(), nullable=False),
        sa.Column("first_opened_at", sa.String(32), nullable=False),
        sa.Column("last_closed_at", sa.String(32), nullable=False),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("research_datasets")
