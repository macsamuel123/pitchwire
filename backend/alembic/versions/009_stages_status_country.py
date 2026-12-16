"""Lead status machine, lead_events, contact country and stage backfill (M14)

- leads.status values are mapped to DRAFT|APPROVED|REJECTED|SENT through STATUS_MAP. A value not
  in the map (there should be none) becomes DRAFT, so a person reviews it again.
- lead_events records every status change and draft reset.
- contact_intel.country: ISO 3166-1 alpha-2 country of the contact, nullable.
- lead_stages gets a row per pipeline stage for every existing lead (see _backfill_status).

Data policy:
- Upgrade rewrites old status values as in STATUS_MAP. The map is many-to-one (NEW and DRAFT
  both become DRAFT), so the downgrade cannot restore NEW or FILTERED: it leaves the four new
  values, which the old model also accepts.
- Downgrade drops lead_events and contact_intel.country (their data is deleted) and deletes the
  backfilled lead_stages rows for every stage except scoring. Scoring rows stay: 007 created
  that stage and they are valid there.
"""

from datetime import datetime, timezone

import sqlalchemy as sa

from alembic import op

revision = "009"
down_revision = "008"
branch_labels = None
depends_on = None

# Old status → new status. Frozen here; one test per entry.
STATUS_MAP = {
    "NEW": "DRAFT",
    "DRAFT": "DRAFT",
    "FILTERED": "REJECTED",
    "APPROVED": "APPROVED",
    "REJECTED": "REJECTED",
    "SENT": "SENT",
}
UNMAPPED = "DRAFT"
BACKFILLED_STAGES = ("search", "noise_gate", "contact", "pitch")  # deleted again on downgrade
ALL_STAGES = ("search", "noise_gate", "scoring", "contact", "pitch")


def upgrade() -> None:
    conn = op.get_bind()
    for old, new in STATUS_MAP.items():
        if old != new:
            conn.execute(
                sa.text("UPDATE leads SET status = :new WHERE status = :old"),
                {"new": new, "old": old},
            )
    known = ", ".join(f"'{v}'" for v in sorted(set(STATUS_MAP.values())))
    conn.execute(
        sa.text(f"UPDATE leads SET status = :draft WHERE status NOT IN ({known})"),
        {"draft": UNMAPPED},
    )

    op.create_table(
        "lead_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "lead_id", sa.Integer(), sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_lead_events_lead_id", "lead_events", ["lead_id"])
    with op.batch_alter_table("contact_intel") as batch:
        batch.add_column(sa.Column("country", sa.String(2), nullable=True))

    _backfill_stages(conn)


def _backfill_status(conn: sa.Connection, lead_id: int, stage: str, row: sa.Row) -> str:
    if stage in ("search", "noise_gate"):
        return "done"  # an existing lead already got past both
    if stage == "scoring":
        scored = conn.execute(
            sa.text("SELECT 1 FROM lead_scores WHERE lead_id = :id"), {"id": lead_id}
        ).first()
        return "done" if scored else "pending"
    if stage == "contact":
        has_contact = conn.execute(
            sa.text("SELECT 1 FROM contact_intel WHERE lead_id = :id"), {"id": lead_id}
        ).first()
        return "done" if has_contact or row.contact_email else "pending"
    return "done" if row.draft_pitch_text else "pending"  # pitch


def _backfill_stages(conn: sa.Connection) -> None:
    now = datetime.now(timezone.utc)
    leads = conn.execute(sa.text("SELECT id, contact_email, draft_pitch_text FROM leads")).all()
    for row in leads:
        existing = {
            r[0]
            for r in conn.execute(
                sa.text("SELECT stage FROM lead_stages WHERE lead_id = :id"), {"id": row.id}
            )
        }
        for stage in ALL_STAGES:
            if stage in existing:
                continue
            conn.execute(
                sa.text(
                    "INSERT INTO lead_stages (lead_id, stage, status, updated_at) "
                    "VALUES (:id, :stage, :status, :now)"
                ),
                {
                    "id": row.id,
                    "stage": stage,
                    "status": _backfill_status(conn, row.id, stage, row),
                    "now": now,
                },
            )


def downgrade() -> None:
    conn = op.get_bind()
    stages = ", ".join(f"'{s}'" for s in BACKFILLED_STAGES)
    conn.execute(sa.text(f"DELETE FROM lead_stages WHERE stage IN ({stages})"))
    with op.batch_alter_table("contact_intel") as batch:
        batch.drop_column("country")
    op.drop_index("ix_lead_events_lead_id", table_name="lead_events")
    op.drop_table("lead_events")
