import sqlalchemy as sa

from alembic import op

revision = "20261224_09"
down_revision = "20261222_08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_pattern_plans",
        sa.Column("question", sa.String(160), primary_key=True),
        sa.Column("budget", sa.Integer(), nullable=False),
        sa.Column("external", sa.Integer(), nullable=False),
    )
    op.create_table(
        "research_pattern_attempts",
        sa.Column(
            "job_id", sa.String(64), sa.ForeignKey("research_pattern_jobs.id"), primary_key=True
        ),
        sa.Column(
            "question",
            sa.String(160),
            sa.ForeignKey("research_pattern_plans.question"),
            nullable=False,
            index=True,
        ),
    )


def downgrade() -> None:
    op.drop_table("research_pattern_attempts")
    op.drop_table("research_pattern_plans")
