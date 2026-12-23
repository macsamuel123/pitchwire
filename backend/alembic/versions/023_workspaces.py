"""Workspaces (M39)

- workspaces: one row per company using Pitchwire. Workspace 1 ("Default") is created and
  every existing row is moved into it, so a self-hosted deployment carries on unchanged.
- workspace_id on every tenant table (leads, outreach, content, logs, usage and the rest), with
  a foreign key to workspaces (cascade on delete) and an index.
- Uniqueness that was global becomes per workspace: lead dedupe keys, case-study ids,
  sequence names, suppressions, email verifications, inbox message ids and post slugs.

Data policy: upgrade keeps every row and assigns it to workspace 1. Downgrade can only restore
the old global uniqueness with one workspace, so it deletes the rows of every workspace other
than 1 (and those workspaces), then drops the column and the table.
"""

from datetime import datetime, timezone

import sqlalchemy as sa

from alembic import op

revision = "023"
down_revision = "022"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "leads",
    "capabilities",
    "outreach_sequences",
    "outreach",
    "contact_intel",
    "pitch_decks",
    "blacklist",
    "lead_scores",
    "lead_stages",
    "runs",
    "llm_usage",
    "api_usage",
    "lead_case_study_matches",
    "search_query_overrides",
    "noise_gate_log",
    "lead_events",
    "suppressions",
    "compliance_audit",
    "email_verifications",
    "inbox_messages",
    "research_briefs",
    "content_posts",
    "content_topics",
    "content_slots",
    "social_posts",
    "content_media",
)

# Rows that point at other tenant rows are deleted children-first on downgrade.
DELETE_ORDER = (
    "content_media",
    "social_posts",
    "content_slots",
    "content_topics",
    "content_posts",
    "research_briefs",
    "inbox_messages",
    "compliance_audit",
    "lead_events",
    "lead_case_study_matches",
    "lead_stages",
    "lead_scores",
    "contact_intel",
    "pitch_decks",
    "outreach",
    "email_verifications",
    "suppressions",
    "noise_gate_log",
    "search_query_overrides",
    "api_usage",
    "llm_usage",
    "runs",
    "blacklist",
    "leads",
    "capabilities",
    "outreach_sequences",
)

SQLITE_NAMES = {"uq": "uq_%(table_name)s_%(column_0_name)s"}


def _is_sqlite() -> bool:
    return op.get_bind().dialect.name == "sqlite"


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    workspaces = sa.table(
        "workspaces",
        sa.column("id", sa.Integer()),
        sa.column("name", sa.String()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        workspaces, [{"id": 1, "name": "Default", "created_at": datetime.now(timezone.utc)}]
    )
    if not _is_sqlite():
        op.execute("SELECT setval(pg_get_serial_sequence('workspaces', 'id'), 1)")

    for table in TENANT_TABLES:
        with op.batch_alter_table(table) as batch:
            batch.add_column(
                sa.Column("workspace_id", sa.Integer(), nullable=False, server_default="1")
            )
            batch.create_foreign_key(
                f"fk_{table}_workspace_id",
                "workspaces",
                ["workspace_id"],
                ["id"],
                ondelete="CASCADE",
            )
            batch.create_index(f"ix_{table}_workspace_id", ["workspace_id"])
        # Existing rows are in workspace 1 now; new rows must say which workspace they're in.
        with op.batch_alter_table(table) as batch:
            batch.alter_column("workspace_id", server_default=None)

    # Global uniqueness becomes per workspace.
    op.drop_index("uq_leads_dedupe_key", table_name="leads")
    op.create_index("uq_leads_dedupe_key", "leads", ["workspace_id", "dedupe_key"], unique=True)
    op.drop_index("ix_content_posts_slug", table_name="content_posts")
    op.create_index("ix_content_posts_slug", "content_posts", ["slug"])
    with op.batch_alter_table("content_posts") as batch:
        batch.create_unique_constraint("uq_content_posts_slug", ["workspace_id", "slug"])

    for table, name, columns in (
        ("capabilities", "uq_capabilities_external_id", ["external_id"]),
        ("suppressions", "uq_suppressions_email_domain", ["email", "domain"]),
        ("email_verifications", "uq_email_verifications_email", ["email"]),
        ("inbox_messages", "uq_inbox_messages_message_id", ["message_id"]),
    ):
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(name, type_="unique")
            batch.create_unique_constraint(name, ["workspace_id", *columns])

    # outreach_sequences.name was unique without a name (002).
    if _is_sqlite():
        with op.batch_alter_table("outreach_sequences", naming_convention=SQLITE_NAMES) as batch:
            batch.drop_constraint("uq_outreach_sequences_name", type_="unique")
    else:
        op.drop_constraint("outreach_sequences_name_key", "outreach_sequences", type_="unique")
    with op.batch_alter_table("outreach_sequences") as batch:
        batch.create_unique_constraint("uq_outreach_sequences_ws_name", ["workspace_id", "name"])


def downgrade() -> None:
    for table in DELETE_ORDER:
        op.execute(sa.text(f"DELETE FROM {table} WHERE workspace_id <> 1"))
    op.execute(sa.text("DELETE FROM workspaces WHERE id <> 1"))

    with op.batch_alter_table("outreach_sequences") as batch:
        batch.drop_constraint("uq_outreach_sequences_ws_name", type_="unique")
    if _is_sqlite():
        with op.batch_alter_table("outreach_sequences") as batch:
            batch.create_unique_constraint("uq_outreach_sequences_name", ["name"])
    else:
        op.create_unique_constraint("outreach_sequences_name_key", "outreach_sequences", ["name"])

    for table, name, columns in (
        ("capabilities", "uq_capabilities_external_id", ["external_id"]),
        ("suppressions", "uq_suppressions_email_domain", ["email", "domain"]),
        ("email_verifications", "uq_email_verifications_email", ["email"]),
        ("inbox_messages", "uq_inbox_messages_message_id", ["message_id"]),
    ):
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(name, type_="unique")
            batch.create_unique_constraint(name, columns)

    with op.batch_alter_table("content_posts") as batch:
        batch.drop_constraint("uq_content_posts_slug", type_="unique")
    op.drop_index("ix_content_posts_slug", table_name="content_posts")
    op.create_index("ix_content_posts_slug", "content_posts", ["slug"], unique=True)
    op.drop_index("uq_leads_dedupe_key", table_name="leads")
    op.create_index("uq_leads_dedupe_key", "leads", ["dedupe_key"], unique=True)

    for table in TENANT_TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_workspace_id")
            batch.drop_constraint(f"fk_{table}_workspace_id", type_="foreignkey")
            batch.drop_column("workspace_id")
    op.drop_table("workspaces")
