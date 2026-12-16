"""Compliance gate: suppressions and compliance_audit (M15)

- suppressions: addresses or whole domains that are never sent to (unsubscribes and manual).
- compliance_audit: one row per rule per send attempt, passed or blocked.

Data policy: new tables only; no existing data changes. Downgrade drops both tables, which
deletes the suppression list and the audit history.
"""

import sqlalchemy as sa

from alembic import op

revision = "010"
down_revision = "009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "suppressions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(320), nullable=True),
        sa.Column("domain", sa.String(255), nullable=True),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("email", "domain", name="uq_suppressions_email_domain"),
    )
    op.create_index("ix_suppressions_email", "suppressions", ["email"])
    op.create_index("ix_suppressions_domain", "suppressions", ["domain"])
    op.create_table(
        "compliance_audit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "lead_id", sa.Integer(), sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("rule_id", sa.String(128), nullable=False),
        sa.Column("region", sa.String(16), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outreach_id", sa.Integer(), sa.ForeignKey("outreach.id"), nullable=True),
    )
    op.create_index("ix_compliance_audit_lead_id", "compliance_audit", ["lead_id"])


def downgrade() -> None:
    op.drop_index("ix_compliance_audit_lead_id", table_name="compliance_audit")
    op.drop_table("compliance_audit")
    op.drop_index("ix_suppressions_domain", table_name="suppressions")
    op.drop_index("ix_suppressions_email", table_name="suppressions")
    op.drop_table("suppressions")
