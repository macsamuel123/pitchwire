from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

import models
import schemas
from consultancy.loader import get_config
from db import get_db
from services import (
    budget,
    compliance,
    conversations,
    email_sender,
    followups,
    lead_status,
    replies,
)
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
    message_id = email_sender.new_message_id(sender.email)
    ok, error = await email_sender.send_email(
        to=message.to,
        subject=message.subject,
        body=message.body,
        from_email=f"{sender.name} <{sender.email}>",
        attachment_path=attachment_path,
        message_id=message_id,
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
        # Threading for follow-ups (M21)
        step=0,
        to_email=message.to,
        subject=message.subject,
        thread_subject=message.subject,
        message_id=message_id,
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


# ── Replies (M22) ─────────────────────────────────────────────────────────────


class ReplyCategoryEdit(BaseModel):
    category: str


def _reply_or_404(fn: Any, *args: Any) -> Any:
    try:
        return fn(*args)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/conversations", response_model=List[schemas.ConversationRead])
def list_conversations(db: Session = Depends(get_db)) -> List[schemas.ConversationRead]:
    """The inbox (M61): every lead whose first email went out, with its stage and thread."""
    sender = get_config().company.sender.name
    return [
        schemas.ConversationRead.model_validate(c)
        for c in conversations.list_conversations(db, sender)
    ]


@router.get("/conversations/{lead_id}", response_model=schemas.ConversationRead)
def get_conversation(lead_id: int, db: Session = Depends(get_db)) -> schemas.ConversationRead:
    sender = get_config().company.sender.name
    convo = conversations.get(db, lead_id, sender)
    if convo is None:
        raise HTTPException(status_code=404, detail="No conversation for this lead")
    return schemas.ConversationRead.model_validate(convo)


@router.post("/conversations/{lead_id}/reply", response_model=schemas.ConversationRead)
async def approve_reply(
    lead_id: int, body: schemas.ReplyApproveIn, db: Session = Depends(get_db)
) -> schemas.ConversationRead:
    """Send the operator-approved reply to a warm lead, in the existing thread (M67).

    The POST is the human approval. The reply passes the compliance gate and the suppression
    check on the server before SMTP (INV-10/INV-11); on a failure nothing is sent. On success it
    records the outbound message, moves the stage to in_conversation and clears the draft.
    """
    lead = db.get(models.Lead, lead_id)
    sent = (
        db.execute(
            select(models.Outreach)
            .where(models.Outreach.lead_id == lead_id, models.Outreach.sent_at.isnot(None))
            .order_by(models.Outreach.sent_at.desc())
        ).scalars()
        if lead
        else iter(())
    )
    last_sent = next(iter(sent), None)
    if lead is None or last_sent is None:
        raise HTTPException(status_code=404, detail="No conversation for this lead")

    text = body.body.strip()
    if not text:
        raise HTTPException(status_code=422, detail="The reply is empty")

    to_email = last_sent.to_email or lead.contact_email or ""
    if not to_email:
        raise HTTPException(status_code=422, detail="No contact address for this lead")
    if compliance.is_suppressed(db, to_email):
        raise HTTPException(status_code=409, detail="That address is on the suppression list")

    base_subject = last_sent.thread_subject or last_sent.subject or "our conversation"
    subject = base_subject if base_subject.lower().startswith("re:") else f"Re: {base_subject}"
    message = compliance.build_final_message(lead, to_email, subject, text)
    results = compliance.check(db, message, _recipient_country(db, lead))
    audit_rows = compliance.audit(db, lead, results)
    db.commit()
    failed = [r for r in results if not r.passed]
    if failed:
        raise compliance.ComplianceFailed(failed)

    # Thread onto the lead's newest inbound reply, else onto our last message.
    inbound = db.execute(
        select(models.InboxMessage)
        .where(models.InboxMessage.lead_id == lead_id, models.InboxMessage.message_id.isnot(None))
        .order_by(models.InboxMessage.received_at.desc())
    ).scalars()
    reply_to = next(iter(inbound), None)
    in_reply_to = reply_to.message_id if reply_to else last_sent.message_id
    sender = get_config().company.sender
    message_id = email_sender.new_message_id(sender.email)
    ok, error = await email_sender.send_email(
        to=message.to,
        subject=message.subject,
        body=message.body,
        from_email=f"{sender.name} <{sender.email}>",
        message_id=message_id,
        in_reply_to=in_reply_to,
        references=[in_reply_to] if in_reply_to else None,
    )
    if not ok:
        db.add(
            models.LeadEvent(
                lead_id=lead.id,
                type="reply_send_failed",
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
        step=last_sent.step + 1,
        to_email=message.to,
        subject=message.subject,
        thread_subject=base_subject,
        message_id=message_id,
    )
    db.add(outreach)
    db.flush()
    for row in audit_rows:
        row.outreach_id = outreach.id
    lead.conversation_stage = "in_conversation"
    lead.reply_draft = None
    db.add(
        models.LeadEvent(
            lead_id=lead.id,
            type="reply_sent",
            from_status=lead.status.value,
            to_status=lead.status.value,
            detail=f"to {message.to}",
            created_at=datetime.now(timezone.utc),
        )
    )
    db.commit()
    convo = conversations.get(db, lead_id, sender.name)
    assert convo is not None
    return schemas.ConversationRead.model_validate(convo)


@router.post("/conversations/{lead_id}/stage", response_model=schemas.ConversationRead)
def set_conversation_stage(
    lead_id: int, body: schemas.StageIn, db: Session = Depends(get_db)
) -> schemas.ConversationRead:
    """Move a conversation along its stage (in_conversation, meeting_booked, won, lost, …)."""
    sender = get_config().company.sender.name
    try:
        convo = conversations.set_stage(db, lead_id, body.stage, sender)
    except conversations.StageInvalid as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if convo is None:
        raise HTTPException(status_code=404, detail="No conversation for this lead")
    return schemas.ConversationRead.model_validate(convo)


@router.get("/replies")
def list_replies(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    """Replies matched to a lead, interested and referral first (M22-C6)."""
    return replies.listing(db)


@router.get("/replies/unread-count")
def unread_replies(db: Session = Depends(get_db)) -> Dict[str, int]:
    return {"count": replies.unread_count(db)}


@router.patch("/replies/{reply_id}")
def set_reply_category(reply_id: int, body: ReplyCategoryEdit, db: Session = Depends(get_db)):
    """Correct a reply's category; the new category's actions apply (M22-C5)."""
    return _reply_or_404(replies.set_category, db, reply_id, body.category)


@router.post("/replies/{reply_id}/read")
def mark_reply_read(reply_id: int, db: Session = Depends(get_db)):
    return _reply_or_404(replies.mark_read, db, reply_id)


@router.post("/inbox/poll")
@budget.run_scoped("api:inbox_poll")
async def poll_inbox(db: Session = Depends(get_db)) -> Dict[str, int | bool]:
    """Read the mailbox now (M22-C5)."""
    try:
        return replies.poll(db).as_dict()
    except OSError as exc:  # imaplib raises socket and IMAP errors as OSError subclasses
        raise HTTPException(status_code=502, detail=f"Could not read the mailbox: {exc}") from exc


# ── Follow-ups (M21) ──────────────────────────────────────────────────────────


class FollowupEdit(BaseModel):
    draft_text: str


def _followup_or_404(db: Session, outreach_id: int) -> models.Outreach:
    try:
        return followups._get_open(db, outreach_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/followups")
def list_followups(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    """Follow-up drafts waiting for approval, with their threads (M21-C7)."""
    return followups.queue(db)


@router.get("/followups/preview")
def preview_followups(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    """What a run would draft now. Writes nothing and calls no model (M21-C6)."""
    return followups.preview(db)


@router.post("/followups/run")
@budget.run_scoped("api:followups_run")
async def run_followups(db: Session = Depends(get_db)) -> Dict[str, int]:
    """Draft every follow-up that is due now (M21-C6)."""
    return (await followups.run(db)).as_dict()


@router.patch("/followups/{outreach_id}")
def edit_followup(outreach_id: int, body: FollowupEdit, db: Session = Depends(get_db)):
    """Edit a draft; an approved one goes back to PENDING."""
    _followup_or_404(db, outreach_id)
    try:
        followups.update_text(db, outreach_id, body.draft_text)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    item = next((f for f in followups.queue(db) if f["id"] == outreach_id), None)
    if item is None:
        raise HTTPException(status_code=409, detail="This follow-up's sequence has stopped")
    return item


async def _send_followup(db: Session, outreach_id: int) -> models.Outreach:
    row = _followup_or_404(db, outreach_id)
    try:
        return await followups.send(db, row)
    except followups.SendFailed as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/followups/{outreach_id}/approve")
async def approve_followup(outreach_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Approve and send one follow-up through the compliance gate (M21-C4)."""
    row = await _send_followup(db, outreach_id)
    return {"id": row.id, "status": row.outreach_status.value}


@router.post("/followups/approve-all")
async def approve_all_followups(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Approve and send every open draft; report the ones the gate or SMTP blocked."""
    sent: List[int] = []
    blocked: List[Dict[str, Any]] = []
    for item in followups.queue(db):
        try:
            await _send_followup(db, item["id"])
            sent.append(item["id"])
        except compliance.ComplianceFailed as exc:
            reasons = "; ".join(r.reason for r in exc.failed)
            blocked.append({"id": item["id"], "reason": reasons})
        except (IllegalTransition, HTTPException) as exc:
            detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
            blocked.append({"id": item["id"], "reason": str(detail)})
    return {"sent": sent, "blocked": blocked}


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
