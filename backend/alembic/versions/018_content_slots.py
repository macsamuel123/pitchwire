"""Content calendar slots (M27)

- content_slots: planned posts (due_on, topic, headline, angle) that a person approves before
  anything is written; status proposed | approved | rejected | written; post_id links the
  draft written from the slot.

Data policy: a new table only; nothing existing changes. Downgrade drops it, losing the plan
(posts already written are kept).
"""

import sqlalchemy as sa

from alembic import op

revision = "018"
down_revision = "017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "content_slots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("topic", sa.Text(), nullable=False),
        sa.Column("headline", sa.Text(), nullable=False),
        sa.Column("angle", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column(
            "post_id",
            sa.Integer(),
            sa.ForeignKey("content_posts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_content_slots_due_on", "content_slots", ["due_on"])


def downgrade() -> None:
    op.drop_index("ix_content_slots_due_on", table_name="content_slots")
    op.drop_table("content_slots")
