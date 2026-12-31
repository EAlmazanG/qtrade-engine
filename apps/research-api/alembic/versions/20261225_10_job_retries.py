import sqlalchemy as sa

from alembic import op

revision = "20261225_10"
down_revision = "20261224_09"
branch_labels = None
depends_on = None

TABLES = ("research_runs", "research_experiments", "research_pattern_jobs")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(
            table, sa.Column("generation", sa.Integer(), nullable=False, server_default="0")
        )
        op.add_column(table, sa.Column("retries", sa.JSON(), nullable=False, server_default="[]"))


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "retries")
        op.drop_column(table, "generation")
