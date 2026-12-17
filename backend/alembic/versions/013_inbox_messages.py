"""Replies read from the sending mailbox (M22)

- inbox_messages: one row per message read over IMAP, keyed by its Message-ID so a poll
  never processes a message twice. Matched messages carry the lead and the outreach email
  they answer, a category (rule, AI or operator), and whether a human should check it.
- leads.followups_resume_at: an out-of-office reply pushes the next follow-up back to here.

Data policy: a new table and a new nullable column; nothing existing changes. Downgrade
drops both, which deletes the stored replies (the outreach rows keep replied_at).
"""

import sqlalchemy as sa

from alembic import op

revision = "013"
down_revision = "012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inbox_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("message_id", sa.String(512), nullable=False),
        sa.Column("from_email", sa.String(320), nullable=True),
        sa.Column("subject", sa.String(512), nullable=True),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lead_id", sa.Integer(), sa.ForeignKey("leads.id", ondelete="SET NULL")),
        sa.Column("outreach_id", sa.Integer(), sa.ForeignKey("outreach.id", ondelete="SET NULL")),
        sa.Column("category", sa.String(32), nullable=True),
        sa.Column("category_source", sa.String(16), nullable=True),
        sa.Column("needs_review", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("message_id", name="uq_inbox_messages_message_id"),
    )
    op.create_index("ix_inbox_messages_lead_id", "inbox_messages", ["lead_id"])
    with op.batch_alter_table("leads") as batch:
        batch.add_column(
            sa.Column("followups_resume_at", sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("leads") as batch:
        batch.drop_column("followups_resume_at")
    op.drop_index("ix_inbox_messages_lead_id", table_name="inbox_messages")
    op.drop_table("inbox_messages")
