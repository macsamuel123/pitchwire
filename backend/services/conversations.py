"""Conversations (M61): the inbox view of a lead after its first email went out.

A conversation is a lead with at least one sent outreach. Its thread is the sent outbound
messages (``Outreach``) interleaved with the inbound replies (``InboxMessage``), oldest first.
Its stage is what the operator set (``lead.conversation_stage``) or, when unset, derived from the
data. Stages are separate from the lead status machine (INV-9): they describe the human
relationship, not the send pipeline, so moving one never touches ``lead.status``.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from services import followups

# Derivable stages (set by the system) and operator-only stages (set by hand in the inbox).
DERIVED = ("sent", "replied", "no_reply")
OPERATOR = ("replied", "in_conversation", "meeting_booked", "won", "lost", "no_reply")
STAGES = ("sent", "replied", "in_conversation", "meeting_booked", "won", "lost", "no_reply")


def _sent_outreach(db: Session, lead_id: int) -> list[models.Outreach]:
    rows = db.execute(
        select(models.Outreach)
        .where(models.Outreach.lead_id == lead_id, models.Outreach.sent_at.isnot(None))
        .order_by(models.Outreach.sent_at)
    ).scalars()
    return list(rows)


def _replies(db: Session, lead_id: int) -> list[models.InboxMessage]:
    rows = db.execute(
        select(models.InboxMessage)
        .where(models.InboxMessage.lead_id == lead_id)
        .order_by(models.InboxMessage.received_at)
    ).scalars()
    return list(rows)


def derive_stage(lead: models.Lead, replies: list[models.InboxMessage]) -> str:
    """The stage when the operator hasn't set one: from the data alone."""
    if lead.sequence_stopped_reason == followups.NO_REPLY:
        return "no_reply"
    if replies:
        return "replied"
    return "sent"


def stage_of(lead: models.Lead, replies: list[models.InboxMessage]) -> str:
    return lead.conversation_stage or derive_stage(lead, replies)


def _thread(
    sent: list[models.Outreach], replies: list[models.InboxMessage], sender_name: str
) -> list[dict[str, Any]]:
    items: list[tuple[Any, dict[str, Any]]] = []
    for row in sent:
        items.append(
            (
                row.sent_at,
                {
                    "id": row.id,
                    "direction": "out",
                    "author": sender_name,
                    "body": row.draft_text or "",
                    "at": row.sent_at,
                },
            )
        )
    for msg in replies:
        items.append(
            (
                msg.received_at,
                {
                    "id": msg.id,
                    "direction": "in",
                    "author": msg.from_email or "them",
                    "body": msg.body or "",
                    "at": msg.received_at,
                },
            )
        )
    items.sort(key=lambda pair: (pair[0] is None, pair[0]))
    return [entry for _, entry in items]


def to_conversation(db: Session, lead: models.Lead, sender_name: str) -> dict[str, Any]:
    sent = _sent_outreach(db, lead.id)
    replies = _replies(db, lead.id)
    thread = _thread(sent, replies, sender_name)
    last = thread[-1] if thread else None
    snippet = (last["body"][:120] if last else "").replace("\n", " ").strip()
    return {
        "lead_id": lead.id,
        "company_name": lead.company_name,
        "contact_name": lead.contact_name,
        "contact_email": lead.contact_email,
        "stage": stage_of(lead, replies),
        "draft_reply": lead.reply_draft,  # a warm-lead reply waiting for approval (M67)
        "last_message_at": last["at"] if last else None,
        "last_message_snippet": snippet,
        "thread": thread,
    }


def list_conversations(db: Session, sender_name: str) -> list[dict[str, Any]]:
    """Every lead with at least one sent email, newest activity first."""
    sent_lead_ids = (
        db.execute(
            select(models.Outreach.lead_id).where(models.Outreach.sent_at.isnot(None)).distinct()
        )
        .scalars()
        .all()
    )
    leads = db.execute(select(models.Lead).where(models.Lead.id.in_(sent_lead_ids))).scalars()
    convos = [to_conversation(db, lead, sender_name) for lead in leads]
    convos.sort(key=lambda c: (c["last_message_at"] is None, c["last_message_at"]), reverse=True)
    return convos


def get(db: Session, lead_id: int, sender_name: str) -> dict[str, Any] | None:
    lead = db.get(models.Lead, lead_id)
    if lead is None or not _sent_outreach(db, lead_id):
        return None
    return to_conversation(db, lead, sender_name)


class StageInvalid(Exception):
    """The requested stage isn't one an operator can set."""


def set_stage(db: Session, lead_id: int, stage: str, sender_name: str) -> dict[str, Any] | None:
    if stage not in OPERATOR:
        raise StageInvalid(f"{stage!r} is not a stage (one of: {', '.join(OPERATOR)})")
    lead = db.get(models.Lead, lead_id)
    if lead is None or not _sent_outreach(db, lead_id):
        return None
    lead.conversation_stage = stage
    db.commit()
    return to_conversation(db, lead, sender_name)
