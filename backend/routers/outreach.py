from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

import models
import schemas
from consultancy.loader import get_config
from db import get_db
from services import compliance, email_sender, lead_status
from services.errors import IllegalTransition

router = APIRouter(prefix="/outreach", tags=["outreach"])


class SendRequest(BaseModel):
    to_email: str
    subject: str
    body_text: Optional[str] = None


def _recipient_country(db: Session, lead: models.Lead) -> Optional[str]:
    contact = db.query(models.ContactIntel).filter(models.ContactIntel.lead_id == lead.id).first()
    return contact.country if contact else None


def _final_message(db: Session, lead: models.Lead, body: SendRequest) -> compliance.FinalMessage:
    draft = body.body_text if body.body_text is not None else (lead.draft_pitch_text or "")
    if not draft.strip():
        raise HTTPException(status_code=422, detail="No pitch text: generate or type a pitch first")
    return compliance.build_final_message(lead, body.to_email, body.subject, draft)


@router.post("/leads/{lead_id}/compliance-check")
def compliance_check(lead_id: int, body: SendRequest, db: Session = Depends(get_db)):
    """Preview the final message (draft plus footer) and every rule that applies to it."""
    lead = _get_lead(db, lead_id)
    message = _final_message(db, lead, body)
    results = compliance.check(db, message, _recipient_country(db, lead))
    return {
        "final_message": {"to": message.to, "subject": message.subject, "body": message.body},
        "results": [r.as_dict() for r in results],
        "passed": all(r.passed for r in results),
        "recipient_country": _recipient_country(db, lead),
    }


@router.post("/leads/{lead_id}/send-pitch")
async def send_pitch_email(lead_id: int, body: SendRequest, db: Session = Depends(get_db)):
    """Send an APPROVED lead's pitch, after the compliance gate passes on the server (INV-10).

    - Not APPROVED: 409, nothing checked or sent.
    - A rule fails: 409 with the failed rules; SMTP is never called; the lead stays APPROVED.
    - SMTP fails: 502; the lead stays APPROVED and the failure is logged as an event.
    - Success: the sender moves the lead to SENT.
    Every attempt that reaches the gate writes compliance_audit rows and a lead_events row.
    """
    lead = _get_lead(db, lead_id)
    if not lead_status.can_transition(lead.status, models.LeadStatus.SENT, lead_status.SENDER):
        raise IllegalTransition(
            f"Only an APPROVED lead can be sent; this one is {lead.status.value}"
        )
    if body.body_text is not None and body.body_text != lead.draft_pitch_text:
        raise IllegalTransition(
            "The pitch was edited after approval: save it and approve the lead again before sending"
        )
    message = _final_message(db, lead, body)
    results = compliance.check(db, message, _recipient_country(db, lead))
    audit_rows = compliance.audit(db, lead, results)
    db.commit()
    failed = [r for r in results if not r.passed]
    if failed:
        raise compliance.ComplianceFailed(failed)

    attachment_path = _uploaded_deck_path(db, lead_id)
    sender = get_config().company.sender
    ok, error = await email_sender.send_email(
        to=message.to,
        subject=message.subject,
        body=message.body,
        from_email=f"{sender.name} <{sender.email}>",
        attachment_path=attachment_path,
    )
    if not ok:
        db.add(
            models.LeadEvent(
                lead_id=lead.id,
                type="send_failed",
                from_status=lead.status.value,
                to_status=lead.status.value,
                detail=error,
                created_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
        raise HTTPException(status_code=502, detail=f"Email send failed: {error}")

    outreach = models.Outreach(
        lead_id=lead_id,
        draft_text=message.body,
        outreach_status=models.OutreachStatus.SENT,
        sent_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db.add(outreach)
    db.flush()
    for row in audit_rows:
        row.outreach_id = outreach.id
    lead_status.transition(
        db, lead, models.LeadStatus.SENT, actor=lead_status.SENDER, detail=f"to {message.to}"
    )
    db.commit()
    return {"lead_id": lead_id, "status": "sent", "to": message.to}


def _get_lead(db: Session, lead_id: int) -> models.Lead:
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")
    return lead


def _uploaded_deck_path(db: Session, lead_id: int) -> Optional[str]:
    uploaded = (
        db.query(models.PitchDeck)
        .filter(
            models.PitchDeck.lead_id == lead_id,
            models.PitchDeck.provider == "upload",
            models.PitchDeck.status == models.DeckStatus.READY,
        )
        .first()
    )
    if uploaded and uploaded.deck_url:
        candidate = Path(__file__).parent.parent / uploaded.deck_url.lstrip("/")
        if candidate.exists():
            return str(candidate)
    return None


@router.get("/")
def list_outreach(db: Session = Depends(get_db)):
    from sqlalchemy.orm import joinedload

    items = (
        db.query(models.Outreach)
        .options(joinedload(models.Outreach.lead))
        .order_by(models.Outreach.created_at.desc())
        .all()
    )
    results = []
    for item in items:
        lead = item.lead
        results.append(
            {
                "id": item.id,
                "lead_id": item.lead_id,
                "draft_text": item.draft_text,
                "sequence_id": item.sequence_id,
                "matched_capability_ids": item.matched_capability_ids or [],
                "outreach_status": item.outreach_status,
                "sent_at": item.sent_at,
                "opened": item.opened,
                "opened_at": item.opened_at,
                "clicked_at": item.clicked_at,
                "replied_at": item.replied_at,
                "deck_id": item.deck_id,
                "created_at": item.created_at,
                "company_name": lead.company_name if lead else None,
                "contact_title": lead.contact_title if lead else None,
            }
        )
    return results


@router.get("/sequences", response_model=List[schemas.OutreachSequenceRead])
def list_sequences(db: Session = Depends(get_db)):
    return db.query(models.OutreachSequence).all()


@router.post("/sequences", response_model=schemas.OutreachSequenceRead, status_code=201)
def create_sequence(body: schemas.OutreachSequenceCreate, db: Session = Depends(get_db)):
    seq = models.OutreachSequence(**body.model_dump())
    db.add(seq)
    db.commit()
    db.refresh(seq)
    return seq


@router.get("/{outreach_id}", response_model=schemas.OutreachRead)
def get_outreach(outreach_id: int, db: Session = Depends(get_db)):
    item = db.get(models.Outreach, outreach_id)
    if not item:
        raise HTTPException(status_code=404, detail=f"Outreach {outreach_id} not found")
    return item


@router.post("/", response_model=schemas.OutreachRead, status_code=201)
def create_outreach(body: schemas.OutreachCreate, db: Session = Depends(get_db)):
    lead = db.get(models.Lead, body.lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {body.lead_id} not found")
    item = models.Outreach(**body.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.post("/{outreach_id}/mark-sent", response_model=schemas.OutreachRead)
def mark_sent(outreach_id: int, db: Session = Depends(get_db)):
    item = db.get(models.Outreach, outreach_id)
    if not item:
        raise HTTPException(status_code=404, detail=f"Outreach {outreach_id} not found")
    item.outreach_status = models.OutreachStatus.SENT
    item.sent_at = datetime.utcnow()
    db.commit()
    db.refresh(item)
    return item


@router.post("/{outreach_id}/mark-opened", response_model=schemas.OutreachRead)
def mark_opened(outreach_id: int, db: Session = Depends(get_db)):
    item = db.get(models.Outreach, outreach_id)
    if not item:
        raise HTTPException(status_code=404, detail=f"Outreach {outreach_id} not found")
    item.opened = True
    item.opened_at = item.opened_at or datetime.utcnow()
    db.commit()
    db.refresh(item)
    return item
