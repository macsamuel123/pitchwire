"""LinkedIn messages for a lead's contact, sent by hand (M51).

LinkedIn's API doesn't let tools send messages, so the model drafts one short message, a person
edits it, copies it, sends it on LinkedIn themselves and marks it sent here. Marking it sent is
recorded as a ``dm_sent`` lead event; the lead's own status is never touched, because only the
email sender may set ``SENT`` (INV-9).
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from services import buying_signals, llm, output_check, prompts
from services.budget import utcnow
from services.dedupe import normalise_company
from services.errors import IllegalTransition, ProviderError

logger = logging.getLogger(__name__)

DRAFT, SENT = "draft", "sent"
MAX_CHARS = 300  # a LinkedIn connection note


class DmNotFound(LookupError):
    """No such lead or message. Maps to HTTP 404."""


def warnings_for(text: str) -> list[str]:
    warnings = []
    if not text.strip():
        warnings.append("The message is empty")
    if len(text) > MAX_CHARS:
        warnings.append(f"{len(text)} characters; a connection note allows {MAX_CHARS}")
    return warnings


def _lead(db: Session, lead_id: int) -> models.Lead:
    lead = db.get(models.Lead, lead_id)
    if lead is None:
        raise DmNotFound(f"Lead {lead_id} not found")
    return lead


def for_lead(db: Session, lead_id: int) -> models.LinkedInDm | None:
    _lead(db, lead_id)
    return db.scalars(select(models.LinkedInDm).where(models.LinkedInDm.lead_id == lead_id)).first()


def get(db: Session, dm_id: int) -> models.LinkedInDm:
    row = db.get(models.LinkedInDm, dm_id)
    if row is None:
        raise DmNotFound(f"Message {dm_id} not found")
    return row


def draft(db: Session, lead_id: int) -> models.LinkedInDm:
    """Draft, or redraft, the lead's message. A sent message can't be redrafted. Needs a run
    scope."""
    lead = _lead(db, lead_id)
    row = for_lead(db, lead_id)
    if row is not None and row.status == SENT:
        raise IllegalTransition("This message was already sent")
    key = normalise_company(lead.company_name)
    engager = buying_signals.latest_engager(db, key)
    person_name = (engager.person_name if engager else None) or lead.contact_name or ""
    person_title = (engager.person_title if engager else None) or lead.contact_title or ""
    company = get_config().company
    prompt = prompts.render(
        "linkedin_dm.j2",
        company=company,
        sender_name=company.sender.name,
        lead=lead,
        person={"name": person_name, "title": person_title},
        first_name=person_name.split(" ")[0] if person_name else "",
        engagement=engager.headline if engager else "",
        evidence=buying_signals._evidence(db, key)[:4_000],
        max_chars=MAX_CHARS,
    )
    db.commit()
    text = llm.complete("linkedin_dm", prompt, max_tokens=300).strip()
    if not text:
        raise ProviderError("The model returned an empty message")
    output_check.enforce("linkedin_dm", text, sources=prompt)
    now = utcnow()
    if row is None:
        row = models.LinkedInDm(lead_id=lead.id, status=DRAFT, created_at=now)
        db.add(row)
    row.text = text
    row.profile_url = engager.person_url if engager else row.profile_url
    row.updated_at = now
    db.commit()
    return row


def edit(db: Session, row: models.LinkedInDm, text: str) -> None:
    if row.status == SENT:
        raise IllegalTransition("This message was already sent")
    row.text = text.strip()
    row.updated_at = utcnow()
    db.commit()


def mark_sent(db: Session, row: models.LinkedInDm) -> None:
    """A person sent it on LinkedIn. draft -> sent, once (compare-and-set)."""
    if warnings_for(row.text) and not row.text.strip():
        raise IllegalTransition("The message is empty")
    now = utcnow()
    result = db.execute(
        update(models.LinkedInDm)
        .where(models.LinkedInDm.id == row.id, models.LinkedInDm.status == DRAFT)
        .values(status=SENT, sent_at=now, updated_at=now)
    )
    if not result.rowcount:  # type: ignore[attr-defined]
        db.rollback()
        raise IllegalTransition("This message was already marked sent")
    db.add(
        models.LeadEvent(
            lead_id=row.lead_id,
            type="dm_sent",
            detail="LinkedIn message sent by hand",
            created_at=now,
        )
    )
    db.commit()
    db.refresh(row)


def as_dict(row: models.LinkedInDm) -> dict[str, Any]:
    return {
        "id": row.id,
        "lead_id": row.lead_id,
        "text": row.text,
        "profile_url": row.profile_url,
        "status": row.status,
        "max_chars": MAX_CHARS,
        "warnings": warnings_for(row.text),
        "created_at": row.created_at,
        "sent_at": row.sent_at,
    }
