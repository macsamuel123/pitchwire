"""Follow-up sequences (M21).

After the first email (step 0), up to three follow-ups go out in the same thread, each a set
number of business days after the previous email (``company.yaml`` ``outreach.followups``).

- When a step comes due, ``draft_due`` writes it with one LLM call and stores it as a PENDING
  outreach row. With ``require_approval`` (the default) it waits for a human; otherwise it is
  sent at once.
- ``send`` runs the same server-side compliance gate as the first email, threads the message
  with ``In-Reply-To`` and ``References``, and records audit rows and a lead event.
- A sequence stops for good when the prospect replies, the address or domain is suppressed,
  an email bounces, or the operator presses Stop. Its open drafts are cancelled and nothing
  more is drafted or sent.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from services import compliance, email_sender, llm, output_check, prompts
from services.errors import IllegalTransition, UnsafeOutput

logger = logging.getLogger(__name__)

FOLLOWUP_MAX_TOKENS = 400

REPLIED = "replied"
SUPPRESSED = "suppressed"
BOUNCED = "bounced"
NO_REPLY = "no_reply"
STOPPED_BY_OPERATOR = "stopped_by_operator"

OPEN = (models.OutreachStatus.PENDING, models.OutreachStatus.APPROVED)


class SequenceStopped(IllegalTransition):
    """The follow-up's sequence has stopped, so it can't be sent: 409."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def add_business_days(start: datetime, days: int) -> datetime:
    """``days`` weekdays after ``start``, at the same time of day. Weekends are skipped."""
    current = _aware(start)
    added = 0
    while added < days:
        current += timedelta(days=1)
        if current.weekday() < 5:
            added += 1
    return current


def steps() -> list[int]:
    """Business-day gaps of the configured follow-ups, in order."""
    return [s.after_business_days for s in get_config().company.outreach.followups]


def require_approval() -> bool:
    return get_config().company.outreach.require_approval


# ── Reading a thread ──────────────────────────────────────────────────────────


def _rows(db: Session, lead_id: int) -> list[models.Outreach]:
    return list(
        db.execute(
            select(models.Outreach)
            .where(models.Outreach.lead_id == lead_id)
            .order_by(models.Outreach.step, models.Outreach.id)
        ).scalars()
    )


def sent_thread(db: Session, lead_id: int) -> list[models.Outreach]:
    """The emails already sent to this lead, first email first."""
    return [r for r in _rows(db, lead_id) if r.outreach_status == models.OutreachStatus.SENT]


def stop_reason(db: Session, lead: models.Lead) -> str | None:
    """Why this lead's sequence must not continue, or None. Doesn't write anything."""
    if lead.sequence_stopped_reason:
        return lead.sequence_stopped_reason
    rows = _rows(db, lead.id)
    if any(r.replied_at for r in rows):
        return REPLIED
    if any(r.outreach_status == models.OutreachStatus.BOUNCED for r in rows):
        return BOUNCED
    first = next((r for r in rows if r.step == 0 and r.to_email), None)
    if first and first.to_email and compliance.is_suppressed(db, first.to_email):
        return SUPPRESSED
    # Absolute ceiling: stop chasing after max_followup_days with no reply (M66). The reply,
    # bounce and suppression checks above take precedence, so this only catches silent leads.
    cap = get_config().company.outreach.max_followup_days
    if cap is not None and first and first.sent_at:
        if _now() - _aware(first.sent_at) >= timedelta(days=cap):
            return NO_REPLY
    return None


def stop(db: Session, lead: models.Lead, reason: str) -> int:
    """Stop the sequence and cancel its open drafts. Returns how many drafts were cancelled.

    Stopping twice keeps the first reason.
    """
    cancelled = 0
    for row in _rows(db, lead.id):
        if row.step > 0 and row.outreach_status in OPEN:
            row.outreach_status = models.OutreachStatus.CANCELLED
            row.stopped_reason = reason
            cancelled += 1
    if not lead.sequence_stopped_reason:
        lead.sequence_stopped_reason = reason
        lead.sequence_stopped_at = _now()
        db.add(
            models.LeadEvent(
                lead_id=lead.id,
                type="sequence_stopped",
                from_status=lead.status.value,
                to_status=lead.status.value,
                detail=reason,
                created_at=_now(),
            )
        )
    db.commit()
    return cancelled


# ── What is due ───────────────────────────────────────────────────────────────


@dataclass
class Due:
    lead: models.Lead
    step: int  # 1-based follow-up number
    due_at: datetime
    previous: list[models.Outreach]  # the sent thread


def _next_due(db: Session, lead: models.Lead, gaps: list[int]) -> Due | None:
    thread = sent_thread(db, lead.id)
    if not thread or thread[0].step != 0 or not thread[0].to_email:
        return None  # no first email, or one sent before threading existed
    step = thread[-1].step + 1
    if step > len(gaps):
        return None  # every follow-up was sent
    if any(r.step == step for r in _rows(db, lead.id)):
        return None  # already drafted (or cancelled)
    last_sent = thread[-1].sent_at
    if last_sent is None:
        return None
    due_at = add_business_days(last_sent, gaps[step - 1])
    if lead.followups_resume_at:  # an out-of-office reply holds the sequence (M22)
        due_at = max(due_at, _aware(lead.followups_resume_at))
    return Due(lead, step, due_at, thread)


def due(
    db: Session, now: datetime | None = None
) -> tuple[list[Due], list[tuple[models.Lead, str]]]:
    """Follow-ups due now, and SENT leads whose sequence must stop. Writes nothing."""
    now = now or _now()
    gaps = steps()
    if not gaps:
        return [], []
    leads = db.execute(
        select(models.Lead).where(
            models.Lead.status == models.LeadStatus.SENT,
            models.Lead.sequence_stopped_reason.is_(None),
        )
    ).scalars()
    ready: list[Due] = []
    stopping: list[tuple[models.Lead, str]] = []
    for lead in leads:
        reason = stop_reason(db, lead)
        if reason:
            stopping.append((lead, reason))
            continue
        item = _next_due(db, lead, gaps)
        if item and item.due_at <= now:
            ready.append(item)
    return ready, stopping


def preview(db: Session, now: datetime | None = None) -> list[dict[str, Any]]:
    """What a run would draft now (M21-C6). No rows, no LLM calls."""
    ready, _ = due(db, now)
    return [
        {
            "lead_id": d.lead.id,
            "company_name": d.lead.company_name,
            "step": d.step,
            "due_at": d.due_at,
        }
        for d in ready
    ]


# ── Drafting ──────────────────────────────────────────────────────────────────


def _draft_text(d: Due) -> str:
    config = get_config()
    step_cfg = get_config().company.outreach.followups[d.step - 1]
    prompt = prompts.render(
        "followup.j2",
        company=config.company,
        lead=d.lead,
        step=d.step,
        total_steps=len(steps()),
        thread=[{"step": r.step, "body": _body_without_footer(r.draft_text)} for r in d.previous],
        link_note=step_cfg.link_note if step_cfg.link else "",
    )
    text = llm.complete("followup", prompt, max_tokens=FOLLOWUP_MAX_TOKENS)
    output_check.enforce("followup", text, sources=prompt)  # before the configured link
    if step_cfg.link:
        text = f"{text.rstrip()}\n\n{step_cfg.link}"  # exactly as configured, never model-written
    return text


def _body_without_footer(text: str) -> str:
    """The stored message is the draft plus the compliance footer; the model needs the draft."""
    return text.split("\n\n--\n", 1)[0]


def draft(db: Session, d: Due) -> models.Outreach | None:
    """Write one due follow-up as a PENDING row. None if another run drafted it first."""
    first = d.previous[0]
    text = _draft_text(d)  # the LLM call happens before any write (SQLite single writer)
    row = models.Outreach(
        lead_id=d.lead.id,
        step=d.step,
        draft_text=text,
        outreach_status=models.OutreachStatus.PENDING,
        to_email=first.to_email,
        thread_subject=first.thread_subject or first.subject,
        subject=f"{compliance.REPLY_PREFIX}{first.thread_subject or first.subject}",
        due_at=d.due_at,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # the unique (lead_id, step) index: a concurrent run won
        return None
    db.refresh(row)
    return row


@dataclass
class RunResult:
    drafted: int = 0
    sent: int = 0
    stopped: int = 0

    def as_dict(self) -> dict[str, int]:
        return {"drafted": self.drafted, "sent": self.sent, "stopped": self.stopped}


async def run(db: Session, now: datetime | None = None) -> RunResult:
    """Stop what must stop, draft what is due, and send at once if approval isn't required.

    Needs a budget run scope (the drafts are LLM calls).
    """
    result = RunResult()
    ready, stopping = due(db, now)
    for lead, reason in stopping:
        stop(db, lead, reason)
        result.stopped += 1
    for item in ready:
        try:
            row = draft(db, item)
        except UnsafeOutput as exc:  # held for review; the next run drafts it again (M56)
            logger.warning("Follow-up for lead %s was held: %s", item.lead.id, exc)
            continue
        if row is None:
            continue
        result.drafted += 1
        if not require_approval():
            try:
                await send(db, row)
                result.sent += 1
            except (compliance.ComplianceFailed, SequenceStopped, SendFailed) as exc:
                logger.warning("Follow-up %s was drafted but not sent: %s", row.id, exc)
    return result


# ── Sending ───────────────────────────────────────────────────────────────────


class SendFailed(RuntimeError):
    """SMTP refused the follow-up: 502. The row stays APPROVED for a retry."""


def _get_open(db: Session, outreach_id: int) -> models.Outreach:
    row = db.get(models.Outreach, outreach_id)
    if row is None or row.step == 0:
        raise LookupError(f"Follow-up {outreach_id} not found")
    if row.outreach_status not in OPEN:
        raise IllegalTransition(
            f"This follow-up is {row.outreach_status.value}; only a draft can be edited or sent"
        )
    return row


def update_text(db: Session, outreach_id: int, text: str) -> models.Outreach:
    """Edit a draft. An approved one goes back to PENDING, like an edited pitch (INV-9)."""
    row = _get_open(db, outreach_id)
    if not text.strip():
        raise ValueError("The follow-up is empty")
    row.draft_text = text
    row.outreach_status = models.OutreachStatus.PENDING
    db.commit()
    return row


def _final_message(db: Session, row: models.Outreach, lead: models.Lead) -> compliance.FinalMessage:
    assert row.to_email and row.thread_subject
    return compliance.build_final_message(
        lead, row.to_email, row.thread_subject, row.draft_text, reply=True
    )


def _recipient_country(db: Session, lead: models.Lead) -> str | None:
    contact = db.execute(
        select(models.ContactIntel).where(models.ContactIntel.lead_id == lead.id)
    ).scalar_one_or_none()
    return contact.country if contact else None


async def send(db: Session, row: models.Outreach) -> models.Outreach:
    """Approve and send one follow-up through the compliance gate (M21-C4)."""
    lead = db.get(models.Lead, row.lead_id)
    assert lead is not None
    reason = stop_reason(db, lead)
    if reason:
        stop(db, lead, reason)
        raise SequenceStopped(f"This sequence has stopped ({reason}); the follow-up was cancelled")
    row.outreach_status = models.OutreachStatus.APPROVED
    db.commit()

    message = _final_message(db, row, lead)
    results = compliance.check(db, message, _recipient_country(db, lead))
    audit_rows = compliance.audit(db, lead, results)
    for audit_row in audit_rows:
        audit_row.outreach_id = row.id
    db.commit()
    failed = [r for r in results if not r.passed]
    if failed:
        raise compliance.ComplianceFailed(failed)

    thread = sent_thread(db, lead.id)
    references = [r.message_id for r in thread if r.message_id]
    sender = get_config().company.sender
    from_email = f"{sender.name} <{sender.email}>"
    message_id = email_sender.new_message_id(sender.email)
    ok, error = await email_sender.send_email(
        to=message.to,
        subject=message.subject,
        body=message.body,
        from_email=from_email,
        message_id=message_id,
        in_reply_to=references[-1] if references else None,
        references=references or None,
    )
    if not ok:
        _event(db, lead, "followup_failed", f"step {row.step}: {error}")
        raise SendFailed(f"Email send failed: {error}")

    row.outreach_status = models.OutreachStatus.SENT
    row.sent_at = _now().replace(tzinfo=None)
    row.message_id = message_id
    row.subject = message.subject
    row.draft_text = message.body
    _event(db, lead, "followup_sent", f"step {row.step} to {message.to}")
    return row


def _event(db: Session, lead: models.Lead, kind: str, detail: str) -> None:
    db.add(
        models.LeadEvent(
            lead_id=lead.id,
            type=kind,
            from_status=lead.status.value,
            to_status=lead.status.value,
            detail=detail,
            created_at=_now(),
        )
    )
    db.commit()


# ── The queue and the timeline ────────────────────────────────────────────────


def queue(db: Session) -> list[dict[str, Any]]:
    """Open follow-up drafts with their thread, oldest due first (M21-C7)."""
    rows = db.execute(
        select(models.Outreach)
        .where(models.Outreach.step > 0, models.Outreach.outreach_status.in_(OPEN))
        .order_by(models.Outreach.due_at, models.Outreach.id)
    ).scalars()
    total = len(steps())
    items = []
    for row in rows:
        lead = db.get(models.Lead, row.lead_id)
        if lead is None or lead.sequence_stopped_reason:
            continue
        items.append(
            {
                "id": row.id,
                "lead_id": lead.id,
                "company_name": lead.company_name,
                "step": row.step,
                "total_steps": max(total, row.step),
                "to_email": row.to_email,
                "subject": row.subject,
                "draft_text": row.draft_text,
                "status": row.outreach_status.value,
                "due_at": row.due_at,
                "thread": [
                    {
                        "step": m.step,
                        "subject": m.subject or "",
                        "body": _body_without_footer(m.draft_text),
                        "sent_at": m.sent_at,
                    }
                    for m in sent_thread(db, lead.id)
                ],
            }
        )
    return items


_TIMELINE_STATUS = {
    models.OutreachStatus.SENT: "sent",
    models.OutreachStatus.PENDING: "drafted",
    models.OutreachStatus.APPROVED: "approved",
    models.OutreachStatus.CANCELLED: "cancelled",
}


def timeline(db: Session, lead: models.Lead) -> dict[str, Any]:
    """Each email of the sequence, sent or still to come (M21-C7)."""
    gaps = steps()
    rows = {r.step: r for r in _rows(db, lead.id) if r.step == 0 or r.step <= len(gaps)}
    stopped = lead.sequence_stopped_reason
    items: list[dict[str, Any]] = []
    previous_sent: datetime | None = None
    for step in range(0, len(gaps) + 1):
        row = rows.get(step)
        if row is not None and (step == 0 or row.outreach_status in _TIMELINE_STATUS):
            status = _TIMELINE_STATUS.get(row.outreach_status, "sent")
            if stopped and status in ("drafted", "approved"):
                status = "cancelled"
            items.append(
                {
                    "step": step,
                    "status": status,
                    "subject": row.subject,
                    "due_at": row.due_at,
                    "sent_at": row.sent_at,
                }
            )
            previous_sent = row.sent_at
            continue
        if step == 0:
            break  # never sent: no sequence
        due_at = add_business_days(previous_sent, gaps[step - 1]) if previous_sent else None
        items.append(
            {
                "step": step,
                "status": "cancelled" if stopped else "scheduled",
                "subject": None,
                "due_at": due_at,
                "sent_at": None,
            }
        )
        previous_sent = None  # later steps are timed from an email that isn't sent yet
    return {
        "lead_id": lead.id,
        "stopped_reason": stopped,
        "stopped_at": lead.sequence_stopped_at,
        "steps": items,
    }
