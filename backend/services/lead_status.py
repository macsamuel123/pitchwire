"""The lead status state machine (INV-9, M14).

The only transitions are DRAFT→APPROVED, DRAFT→REJECTED and APPROVED→SENT, and only the sender
(``actor="sender"``, after SMTP succeeds) may set SENT. Every change writes a ``lead_events`` row.
Editing the pitch or deck of an APPROVED lead puts it back to DRAFT through ``reset_to_draft``.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

import models
from models import LeadStatus
from services.errors import IllegalTransition

ALLOWED: frozenset[tuple[LeadStatus, LeadStatus]] = frozenset(
    {
        (LeadStatus.DRAFT, LeadStatus.APPROVED),
        (LeadStatus.DRAFT, LeadStatus.REJECTED),
        (LeadStatus.APPROVED, LeadStatus.SENT),
    }
)
SENDER = "sender"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _event(
    db: Session,
    lead: models.Lead,
    kind: str,
    old: LeadStatus,
    new: LeadStatus,
    detail: str | None,
) -> None:
    db.add(
        models.LeadEvent(
            lead_id=lead.id,
            type=kind,
            from_status=old.value,
            to_status=new.value,
            detail=detail,
            created_at=_now(),
        )
    )


def can_transition(old: LeadStatus, new: LeadStatus, actor: str) -> bool:
    if (old, new) not in ALLOWED:
        return False
    return new is not LeadStatus.SENT or actor == SENDER


def transition(
    db: Session,
    lead: models.Lead,
    to: LeadStatus,
    actor: str,
    detail: str | None = None,
) -> None:
    """Move ``lead`` to ``to`` and record it. Raises IllegalTransition. Caller commits."""
    old = LeadStatus(lead.status)
    if (old, to) not in ALLOWED:
        raise IllegalTransition(f"A {old.value} lead can't become {to.value}")
    if to is LeadStatus.SENT and actor != SENDER:
        raise IllegalTransition("Only the sender may mark a lead SENT")
    lead.status = to
    lead.updated_at = _now()
    _event(db, lead, "status_change", old, to, detail or f"by {actor}")


def reset_to_draft(db: Session, lead: models.Lead, reason: str) -> bool:
    """An APPROVED lead whose pitch or deck changed must be approved again. Returns True if reset.

    This is not a state-machine transition a user can ask for: it only happens on an edit.
    """
    if LeadStatus(lead.status) is not LeadStatus.APPROVED:
        return False
    lead.status = LeadStatus.DRAFT
    lead.updated_at = _now()
    _event(db, lead, "draft_reset", LeadStatus.APPROVED, LeadStatus.DRAFT, reason)
    return True
