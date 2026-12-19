import sqlalchemy as sa

from alembic import op

revision = "20261219_06"
down_revision = "20261218_05"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_run_summaries",
        sa.Column("run_id", sa.String(64), sa.ForeignKey("research_runs.id"), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
    )
    op.execute("""
        INSERT INTO research_run_summaries (run_id, payload)
        SELECT id, json_object(
            'run_id', id,
            'manifest', json(manifest),
            'first_opened_at', json_extract(report, '$.first_opened_at'),
            'last_closed_at', json_extract(report, '$.last_closed_at'),
            'candle_count', json_extract(report, '$.candle_count'),
            'net_return', json_extract(report, '$.result.net_return'),
            'max_drawdown', json_extract(report, '$.result.max_drawdown'),
            'net_pnl', json_extract(report, '$.result.net_pnl'),
            'total_cost', json_extract(report, '$.result.total_cost'),
            'fill_count', json_array_length(report, '$.result.fills')
        ) FROM research_runs WHERE status = 'completed' AND report IS NOT NULL
    """)


def downgrade() -> None:
    op.drop_table("research_run_summaries")
