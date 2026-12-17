"""Follow-up sequences (M21)

- outreach: step (0 = the first email), to_email, subject, thread_subject, message_id (the
  SMTP Message-ID, so follow-ups and replies thread), due_at, stopped_reason. New statuses
  APPROVED and CANCELLED need no change: the column is a string.
- A partial unique index on (lead_id, step) for step > 0, so two runs can't draft the same
  follow-up twice.
- leads: sequence_stopped_reason and sequence_stopped_at.

Data policy: new nullable columns, and step defaults to 0, so every existing outreach row
becomes a first email. Downgrade drops the columns and the index, which deletes the thread
data; outreach rows and their statuses stay.
"""

import sqlalchemy as sa

from alembic import op

revision = "012"
down_revision = "011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("outreach") as batch:
        batch.add_column(sa.Column("step", sa.Integer(), server_default="0", nullable=False))
        batch.add_column(sa.Column("to_email", sa.String(320), nullable=True))
        batch.add_column(sa.Column("subject", sa.String(512), nullable=True))
        batch.add_column(sa.Column("thread_subject", sa.String(512), nullable=True))
        batch.add_column(sa.Column("message_id", sa.String(255), nullable=True))
        batch.add_column(sa.Column("due_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("stopped_reason", sa.String(64), nullable=True))
    op.create_index(
        "uq_outreach_lead_followup_step",
        "outreach",
        ["lead_id", "step"],
        unique=True,
        sqlite_where=sa.text("step > 0"),
        postgresql_where=sa.text("step > 0"),
    )
    with op.batch_alter_table("leads") as batch:
        batch.add_column(sa.Column("sequence_stopped_reason", sa.String(64), nullable=True))
        batch.add_column(
            sa.Column("sequence_stopped_at", sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("leads") as batch:
        batch.drop_column("sequence_stopped_at")
        batch.drop_column("sequence_stopped_reason")
    op.drop_index("uq_outreach_lead_followup_step", table_name="outreach")
    with op.batch_alter_table("outreach") as batch:
        for column in (
            "stopped_reason",
            "due_at",
            "message_id",
            "thread_subject",
            "subject",
            "to_email",
            "step",
        ):
            batch.drop_column(column)
