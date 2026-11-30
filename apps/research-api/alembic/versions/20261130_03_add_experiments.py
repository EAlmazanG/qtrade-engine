import sqlalchemy as sa

from alembic import op

revision = "20261130_03"
down_revision = "20261130_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    table = "research_experiments"
    op.create_table(
        table,
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "dataset_id", sa.String(64), sa.ForeignKey("research_datasets.id"), nullable=False
        ),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("created_at", sa.String(32), nullable=False),
        sa.Column("configuration", sa.Text(), nullable=False),
        sa.Column("completed_replays", sa.Integer(), nullable=False),
        sa.Column("planned_replays", sa.Integer(), nullable=False),
        sa.Column("report", sa.Text()),
        sa.Column("error_code", sa.String(48)),
    )
    op.create_index("ix_research_experiments_queue", table, ["status", "created_at", "id"])


def downgrade() -> None:
    op.drop_table("research_experiments")
