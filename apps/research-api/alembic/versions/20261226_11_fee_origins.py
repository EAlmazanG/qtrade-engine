import sqlalchemy as sa

from alembic import op

revision = "20261226_11"
down_revision = "20261225_10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_fee_origins",
        sa.Column("kind", sa.String(12), primary_key=True),
        sa.Column("job_id", sa.String(64), primary_key=True),
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("recorded_at", sa.String(40), nullable=False),
        sa.Column("profiles", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("research_fee_origins")
