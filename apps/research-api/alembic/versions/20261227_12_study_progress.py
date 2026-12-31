import sqlalchemy as sa

from alembic import op

revision = "20261227_12"
down_revision = "20261226_11"
branch_labels = None
depends_on = None

table = "research_pattern_jobs"


def upgrade() -> None:
    op.add_column(table, sa.Column("error_code", sa.String(32)))
    op.add_column(table, sa.Column("progress", sa.JSON()))


def downgrade() -> None:
    op.drop_column(table, "progress")
    op.drop_column(table, "error_code")
