"""Topic proposals and draft checks (M26)

- content_topics: topics proposed from web research; status proposed | accepted | rejected.
- content_posts.checks: issues the verification pass found in a draft (JSON, nullable).

Data policy: a new table and a new nullable column; nothing existing changes. Downgrade drops
both, losing the proposals and the recorded checks.
"""

import sqlalchemy as sa

from alembic import op

revision = "017"
down_revision = "016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "content_topics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("topic", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    with op.batch_alter_table("content_posts") as batch:
        batch.add_column(sa.Column("checks", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("content_posts") as batch:
        batch.drop_column("checks")
    op.drop_table("content_topics")
