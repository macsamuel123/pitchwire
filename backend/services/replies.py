"""Replies: match each message to the email it answers, sort it, and act on it (M22).

Sorting:
- Rules first, with no AI call: a bounce (a delivery status notification or a mailer-daemon
  message), an explicit unsubscribe request, and an automatic out-of-office reply.
- Everything else gets one AI call that returns one of the LLM categories. An answer that
  isn't one of them is stored as ``other`` and flagged for a human.

Acting:
- Any matched reply records ``replied_at`` and stops the follow-ups, except an out-of-office
  reply, which holds the next follow-up for a few business days instead.
- ``unsubscribe`` suppresses the address; a bounce marks the email BOUNCED and suppresses it.
- ``interested`` and ``referral`` write a lead event and count towards the unread badge.

The reply text is passed to the prompt as a variable (INV-17) and the stored category comes
only from the parsed answer, so a reply can't steer what happens to it.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from services import compliance, followups, inbox, llm, prompts

logger = logging.getLogger(__name__)

CATEGORIES = (
    "interested",
    "referral",
    "not_now",
    "objection",
    "out_of_office",
    "unsubscribe",
    "bounce",
    "other",
)
LLM_CATEGORIES = tuple(c for c in CATEGORIES if c != "bounce")
HOT = ("interested", "referral")
CLASSIFIER_MAX_TOKENS = 120
PROMPT_CHARS = 4_000

_QUOTE_START = re.compile(
    r"^(>|On .+wrote:\s*$|-{2,}\s*Original Message|From:\s|Sent from my|_{5,})", re.I
)
_UNSUBSCRIBE = re.compile(
    r"\b(unsubscribe|remove me|take me off|opt[ -]?out|stop (emailing|contacting|sending))\b",
    re.I,
)
_BOUNCE_SENDER = re.compile(r"^(mailer-daemon|postmaster)@", re.I)
_BOUNCE_SUBJECT = re.compile(
    r"(undeliver|delivery status notification|returned mail|mail delivery (failed|subsystem))",
    re.I,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def reply_text(body: str) -> str:
    """The new text of a reply: everything above the quoted thread."""
    lines = []
    for line in body.splitlines():
        if _QUOTE_START.match(line.strip()):
            break
        lines.append(line)
    return "\n".join(lines).strip()


def rule_category(raw: inbox.RawMessage) -> str | None:
    """Bounce, unsubscribe or out-of-office when certain from the message itself; else None."""
    if raw.is_dsn or _BOUNCE_SENDER.match(raw.from_email) or _BOUNCE_SUBJECT.search(raw.subject):
        return "bounce"
    if raw.subject.strip().lower() == "unsubscribe":
        return "unsubscribe"
    new_text = reply_text(raw.body)
    if _UNSUBSCRIBE.search(new_text[:500]):
        return "unsubscribe"
    if raw.auto_submitted and raw.auto_submitted != "no":
        return "out_of_office"
    return None


def parse_category(answer: str) -> str | None:
    """The category in the model's JSON answer, or None if it isn't a valid one."""
    match = re.search(r"\{.*\}", answer, re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    category = str(data.get("category", "")).strip().lower() if isinstance(data, dict) else ""
    return category if category in LLM_CATEGORIES else None


def classify(raw: inbox.RawMessage) -> tuple[str, str, bool]:
    """(category, source, needs_review). Needs a budget run scope for the AI call."""
    by_rule = rule_category(raw)
    if by_rule:
        return by_rule, "rule", False
    text = reply_text(raw.body) or raw.body
    prompt = prompts.render("reply_classifier.j2", reply_text=text[:PROMPT_CHARS])
    answer = llm.complete(
        "reply_classifier",
        prompt,
        max_tokens=CLASSIFIER_MAX_TOKENS,
        tier="fast",
        untrusted=(text[:PROMPT_CHARS],),
    )
    category = parse_category(answer)
    if category is None:
        return "other", "ai", True
    return category, "ai", category == "other"


# ── Matching ──────────────────────────────────────────────────────────────────


def match(db: Session, raw: inbox.RawMessage) -> models.Outreach | None:
    """The sent email this message answers: by Message-ID first, else by address."""
    ids = [i for i in [raw.in_reply_to, *raw.references] if i]
    if ids:
        row = (
            db.execute(
                select(models.Outreach)
                .where(models.Outreach.message_id.in_(ids))
                .order_by(models.Outreach.step.desc())
            )
            .scalars()
            .first()
        )
        if row is not None:
            return row
    addresses = [a for a in inbox.recipients(raw) if a]
    if not addresses:
        return None
    return (
        db.execute(
            select(models.Outreach)
            .where(
                func.lower(models.Outreach.to_email).in_(addresses),
                models.Outreach.outreach_status.in_(
                    [models.OutreachStatus.SENT, models.OutreachStatus.BOUNCED]
                ),
            )
            .order_by(models.Outreach.sent_at.desc(), models.Outreach.step.desc())
        )
        .scalars()
        .first()
    )


# ── Acting ────────────────────────────────────────────────────────────────────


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


def apply(db: Session, message: models.InboxMessage) -> None:
    """Carry out what the message's category means for its lead. Safe to call again."""
    if message.lead_id is None or message.outreach_id is None or message.category is None:
        return
    lead = db.get(models.Lead, message.lead_id)
    outreach = db.get(models.Outreach, message.outreach_id)
    if lead is None or outreach is None:
        return
    category = message.category
    address = (outreach.to_email or message.from_email or "").lower()

    if category == "bounce":
        outreach.outreach_status = models.OutreachStatus.BOUNCED
        if address:
            compliance.suppress(db, address, None, "bounce", f"Bounced: {message.subject}")
        db.commit()
        followups.stop(db, lead, followups.BOUNCED)
        return

    if category == "out_of_office":
        delay = get_config().company.outreach.out_of_office_delay_business_days
        resume = followups.add_business_days(message.received_at, delay)
        lead.followups_resume_at = resume
        for row in db.execute(
            select(models.Outreach).where(
                models.Outreach.lead_id == lead.id,
                models.Outreach.step > 0,
                models.Outreach.outreach_status.in_(followups.OPEN),
            )
        ).scalars():
            row.due_at = max(followups._aware(row.due_at), resume) if row.due_at else resume
        _event(db, lead, "reply_out_of_office", f"follow-ups held until {resume:%Y-%m-%d}")
        db.commit()
        return

    outreach.replied_at = outreach.replied_at or message.received_at.replace(tzinfo=None)
    if category == "unsubscribe":
        if address:
            compliance.suppress(db, address, None, "unsubscribe", "Replied asking to unsubscribe")
        db.commit()
        followups.stop(db, lead, followups.SUPPRESSED)
        return
    if category in HOT:
        _event(db, lead, f"reply_{category}", message.from_email or "")
    db.commit()
    followups.stop(db, lead, followups.REPLIED)
    if category in HOT:
        # Draft a reply for the operator to approve (M67). Best-effort: never blocks processing.
        from services import reply_drafter

        reply_drafter.refresh(db, lead)


# ── Polling ───────────────────────────────────────────────────────────────────


@dataclass
class PollResult:
    fetched: int = 0
    matched: int = 0
    unmatched: int = 0
    configured: bool = True  # False when no mailbox is set up, so nothing was read (M57)

    def as_dict(self) -> dict[str, int | bool]:
        return {
            "fetched": self.fetched,
            "matched": self.matched,
            "unmatched": self.unmatched,
            "configured": self.configured,
        }


def _known(db: Session, message_id: str) -> bool:
    return (
        db.execute(
            select(models.InboxMessage.id).where(models.InboxMessage.message_id == message_id)
        ).first()
        is not None
    )


def _is_our_own(raw: inbox.RawMessage) -> bool:
    """A copy of something we sent (some servers file sent mail in INBOX)."""
    sender = get_config().company.sender.email.lower()
    return raw.from_email == sender


def process(db: Session, raw: inbox.RawMessage, result: PollResult) -> None:
    if _known(db, raw.message_id) or _is_our_own(raw):
        return
    result.fetched += 1
    outreach = match(db, raw)
    row = models.InboxMessage(
        message_id=raw.message_id,
        from_email=raw.from_email,
        subject=raw.subject,
        body=raw.body,
        received_at=raw.received_at,
        created_at=_now(),
    )
    if outreach is None:
        result.unmatched += 1
        db.add(row)
        db.commit()
        return
    db.commit()  # release the read transaction before the AI call writes a usage row
    category, source, review = classify(raw)
    row.lead_id = outreach.lead_id
    row.outreach_id = outreach.id
    row.category = category
    row.category_source = source
    row.needs_review = review
    db.add(row)
    db.commit()
    apply(db, row)
    result.matched += 1


def poll(db: Session) -> PollResult:
    """Read the mailbox and process every new message. Needs a budget run scope."""
    result = PollResult(configured=inbox.configured())
    for raw in inbox.fetch():
        process(db, raw, result)
    return result


# ── The Replies view ──────────────────────────────────────────────────────────


def _as_dict(db: Session, message: models.InboxMessage) -> dict[str, Any]:
    lead = db.get(models.Lead, message.lead_id) if message.lead_id else None
    return {
        "id": message.id,
        "lead_id": message.lead_id,
        "company_name": lead.company_name if lead else "",
        "from_email": message.from_email or "",
        "subject": message.subject or "",
        "body": reply_text(message.body or "") or (message.body or ""),
        "category": message.category,
        "category_source": message.category_source,
        "needs_review": message.needs_review,
        "received_at": message.received_at,
        "read_at": message.read_at,
    }


def listing(db: Session) -> list[dict[str, Any]]:
    """Matched replies: interested and referral first, then newest first."""
    rows = list(
        db.execute(
            select(models.InboxMessage).where(models.InboxMessage.lead_id.is_not(None))
        ).scalars()
    )
    rows.sort(
        key=lambda m: (
            m.category in HOT,
            followups._aware(m.received_at),
            m.id,  # same-second arrivals: the one read later first
        ),
        reverse=True,
    )
    return [_as_dict(db, m) for m in rows]


def unread_count(db: Session) -> int:
    return int(
        db.execute(
            select(func.count(models.InboxMessage.id)).where(
                models.InboxMessage.category.in_(HOT),
                models.InboxMessage.read_at.is_(None),
            )
        ).scalar_one()
    )


def get(db: Session, reply_id: int) -> models.InboxMessage:
    row = db.get(models.InboxMessage, reply_id)
    if row is None or row.lead_id is None:
        raise LookupError(f"Reply {reply_id} not found")
    return row


def set_category(db: Session, reply_id: int, category: str) -> dict[str, Any]:
    """An operator's correction (M22-C5): the new category's actions apply.

    Moving away from unsubscribe or bounce never lifts a suppression, and a stopped sequence
    stays stopped: undoing those is a deliberate step elsewhere, not a side effect.
    """
    if category not in CATEGORIES:
        raise ValueError(f"Unknown category {category!r}")
    row = get(db, reply_id)
    row.category = category
    row.category_source = "operator"
    row.needs_review = False
    db.commit()
    apply(db, row)
    return _as_dict(db, row)


def mark_read(db: Session, reply_id: int) -> dict[str, Any]:
    row = get(db, reply_id)
    row.read_at = row.read_at or _now()
    db.commit()
    return _as_dict(db, row)
