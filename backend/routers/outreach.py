from datetime import datetime
from pathlib import Path
from typing import List

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

import models
import schemas
from db import get_db
from services import email_sender, lead_status
from services.errors import IllegalTransition

router = APIRouter(prefix="/outreach", tags=["outreach"])


@router.post("/leads/{lead_id}/send-pitch")
async def send_pitch_email(
    lead_id: int,
    to_email: str = Body(..., embed=True),
    subject: str = Body(..., embed=True),
    body_text: str = Body(None, embed=True),
    db: Session = Depends(get_db),
):
    """Send the approved pitch email for a lead via SMTP.

    Only an APPROVED lead is sent (INV-9). Sending an edited pitch is refused: an edit resets the
    lead to DRAFT, and it must be approved again first.
    """
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")
    if not lead_status.can_transition(lead.status, models.LeadStatus.SENT, lead_status.SENDER):
        raise IllegalTransition(
            f"Only an APPROVED lead can be sent; this one is {lead.status.value}"
        )
    pitch_text = body_text or lead.draft_pitch_text
    if not pitch_text:
        raise HTTPException(
            status_code=400, detail="No pitch text — generate or type a pitch first"
        )
    if body_text and body_text != lead.draft_pitch_text:
        raise IllegalTransition(
            "The pitch was edited after approval: save it and approve the lead again before sending"
        )

    # Attach uploaded deck if one exists for this lead
    uploaded = (
        db.query(models.PitchDeck)
        .filter(
            models.PitchDeck.lead_id == lead_id,
            models.PitchDeck.provider == "upload",
            models.PitchDeck.status == models.DeckStatus.READY,
        )
        .first()
    )
    attachment_path: str | None = None
    if uploaded and uploaded.deck_url:
        candidate = Path(__file__).parent.parent / uploaded.deck_url.lstrip("/")
        if candidate.exists():
            attachment_path = str(candidate)

    ok, error = await email_sender.send_email(
        to=to_email,
        subject=subject,
        body=pitch_text,
        attachment_path=attachment_path,
    )
    if not ok:
        raise HTTPException(status_code=502, detail=f"Email send failed: {error}")

    # Record the send
    outreach = models.Outreach(
        lead_id=lead_id,
        draft_text=lead.draft_pitch_text,
        outreach_status=models.OutreachStatus.SENT,
        sent_at=datetime.utcnow(),
    )
    db.add(outreach)
    lead_status.transition(
        db, lead, models.LeadStatus.SENT, actor=lead_status.SENDER, detail=to_email
    )
    db.commit()
    return {"lead_id": lead_id, "status": "sent", "to": to_email}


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
