import sqlalchemy as sa

from alembic import op

revision = "20261130_02"
down_revision = "20261130_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_runs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "dataset_id", sa.String(64), sa.ForeignKey("research_datasets.id"), nullable=False
        ),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("created_at", sa.String(32), nullable=False),
        sa.Column("parameters", sa.Text(), nullable=False),
        sa.Column("manifest", sa.Text(), nullable=False),
        sa.Column("report", sa.Text()),
        sa.Column("error_code", sa.String(32)),
    )
    op.create_index("ix_research_runs_queue", "research_runs", ["status", "created_at", "id"])


def downgrade() -> None:
    op.drop_table("research_runs")
