import sqlalchemy as sa

from alembic import op

revision = "20261220_07"
down_revision = "20261219_06"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_pattern_jobs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "dataset_id", sa.String(64), sa.ForeignKey("research_datasets.id"), nullable=False
        ),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.Column("configuration", sa.Text(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("report", sa.Text()),
    )


def downgrade() -> None:
    op.drop_table("research_pattern_jobs")
