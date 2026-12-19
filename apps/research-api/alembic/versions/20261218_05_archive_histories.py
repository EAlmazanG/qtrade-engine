import sqlalchemy as sa

from alembic import op

revision = "20261218_05"
down_revision = "20261130_04"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "research_datasets",
        sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("research_datasets", "archived")
