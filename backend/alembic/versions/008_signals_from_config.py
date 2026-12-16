"""Signals, search and noise gate from config (M12)

- leads.signal_category becomes a plain String(64). Existing values are kept as they are; values
  that are not keys of the active config are shown as its fallback category, without rewriting.
- leads.dedupe_key (normalised company name + job URL) with a unique index, so re-ingesting a
  posting never creates a second lead.
- search_query_overrides: operator query overrides that take precedence over signals.yaml.
- noise_gate_log: every posting the gate or the exclusion lists kept out, with its reason.
- runs.summary: the counts of a search run, for GET /scraper/runs/{run_id}.
- blacklist: the operator's blocked companies, keywords and domains. The model and the /blacklist
  routes already used it, but no earlier migration created it.

Data policy:
- Upgrade keeps every lead. The dedupe key is backfilled for leads with a job URL; when several
  existing leads share a key, the oldest (lowest id) keeps it and the others are left NULL, so no
  lead is deleted. Leads without a job URL get no key (manual leads are never deduplicated).
- Downgrade drops dedupe_key, search_query_overrides, noise_gate_log, blacklist and runs.summary
  (their data is deleted) and narrows signal_category back to String(32). Values that are not
  members of the old enum are rewritten to OLD_FALLBACK, because the old model can only load
  enum members.
"""

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import sqlalchemy as sa

from alembic import op

revision = "008"
down_revision = "007"
branch_labels = None
depends_on = None

# The old SignalCategory enum, frozen here so the downgrade does not depend on app code.
OLD_MEMBERS = ("FABRIC_TRANSITION", "IOT_EDGE", "GOVERNANCE_GAP", "GENERAL_MSFT")
OLD_FALLBACK = "GENERAL_MSFT"

_LEGAL_SUFFIXES = {"inc", "incorporated", "ltd", "limited", "llc", "corp", "corporation", "co"}


def _dedupe_key(company: str, url: str) -> str:
    # A frozen copy of services.dedupe.lead_key, so the backfill never changes with app code.
    words = re.sub(r"[^a-z0-9]+", " ", company.lower()).split()
    while words and words[-1] in _LEGAL_SUFFIXES:
        words.pop()
    parts = urlsplit(url.strip())
    query = urlencode(
        [(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith("utm_")]
    )
    normal = urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), query, "")
    ).lower()
    return f"{' '.join(words)}|{normal}"[:512]


def upgrade() -> None:
    with op.batch_alter_table("leads") as batch:
        batch.alter_column(
            "signal_category", type_=sa.String(64), existing_type=sa.String(32), server_default=None
        )
        batch.add_column(sa.Column("dedupe_key", sa.String(512), nullable=True))

    conn = op.get_bind()
    rows = conn.execute(
        sa.text(
            "SELECT id, company_name, job_url FROM leads "
            "WHERE job_url IS NOT NULL AND job_url <> '' ORDER BY id"
        )
    ).all()
    taken: set[str] = set()
    for lead_id, company, url in rows:
        key = _dedupe_key(company or "", url)
        if key in taken:
            continue
        taken.add(key)
        conn.execute(
            sa.text("UPDATE leads SET dedupe_key = :key WHERE id = :id"),
            {"key": key, "id": lead_id},
        )
    op.create_index("uq_leads_dedupe_key", "leads", ["dedupe_key"], unique=True)

    op.create_table(
        "search_query_overrides",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("query", sa.String(255), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "noise_gate_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("runs.id"), nullable=True),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("company_name", sa.String(255), nullable=False),
        sa.Column("job_title", sa.String(255), nullable=False),
        sa.Column("job_url", sa.String(512), nullable=True),
        sa.Column("reason_code", sa.String(32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_noise_gate_log_created_at", "noise_gate_log", ["created_at"])
    with op.batch_alter_table("runs") as batch:
        batch.add_column(sa.Column("summary", sa.JSON(), nullable=True))
    op.create_table(
        "blacklist",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("type", sa.String(64), nullable=True),
        sa.Column("added_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_blacklist_id", "blacklist", ["id"])
    op.create_index("ix_blacklist_name", "blacklist", ["name"])


def downgrade() -> None:
    op.drop_index("ix_blacklist_name", table_name="blacklist")
    op.drop_index("ix_blacklist_id", table_name="blacklist")
    op.drop_table("blacklist")
    with op.batch_alter_table("runs") as batch:
        batch.drop_column("summary")
    op.drop_index("ix_noise_gate_log_created_at", table_name="noise_gate_log")
    op.drop_table("noise_gate_log")
    op.drop_table("search_query_overrides")
    op.drop_index("uq_leads_dedupe_key", table_name="leads")

    conn = op.get_bind()
    members = ", ".join(f"'{m}'" for m in OLD_MEMBERS)
    conn.execute(
        sa.text(
            f"UPDATE leads SET signal_category = :fallback "
            f"WHERE signal_category IS NOT NULL AND signal_category NOT IN ({members})"
        ),
        {"fallback": OLD_FALLBACK},
    )
    with op.batch_alter_table("leads") as batch:
        batch.drop_column("dedupe_key")
        batch.alter_column(
            "signal_category",
            type_=sa.String(32),
            existing_type=sa.String(64),
            server_default=OLD_FALLBACK,
        )
