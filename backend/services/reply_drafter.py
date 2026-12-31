"""Reply drafting (M67): a suggested reply to a warm inbound message, for the operator to approve.

Only interested/referral ("hot") replies get a draft. The inbound text is untrusted, so it is
screened before it reaches the model (``llm.complete(untrusted=...)``, M55) and the draft is run
through the output check (M56) before it is stored. Nothing is ever sent from here — the draft
waits in the inbox until a human approves it.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from consultancy.loader import ConsultancyConfig, get_config
from services import llm, output_check, prompts

logger = logging.getLogger(__name__)

REPLY_MAX_TOKENS = 320
HOT = ("interested", "referral")


def latest_hot_reply(db: Session, lead_id: int) -> models.InboxMessage | None:
    """The newest inbound message that is interested/referral, or None."""
    rows = db.execute(
        select(models.InboxMessage)
        .where(
            models.InboxMessage.lead_id == lead_id,
            models.InboxMessage.category.in_(HOT),
        )
        .order_by(models.InboxMessage.received_at.desc())
    ).scalars()
    return next(iter(rows), None)


def _our_last_message(db: Session, lead_id: int) -> str:
    row = db.execute(
        select(models.Outreach)
        .where(models.Outreach.lead_id == lead_id, models.Outreach.sent_at.isnot(None))
        .order_by(models.Outreach.sent_at.desc())
    ).scalars()
    last = next(iter(row), None)
    return last.draft_text if last else ""


def draft(
    db: Session, lead: models.Lead, reply: models.InboxMessage, config: ConsultancyConfig
) -> str:
    """Write a reply to ``reply`` for ``lead``. Needs a budget run scope (caps, tracing)."""
    company = config.company
    booking_url = company.booking_url
    their_reply = reply.body or ""
    our_message = _our_last_message(db, lead.id)
    system = prompts.render(
        "reply_draft_system.j2",
        company=company,
        sender_name=company.sender.name,
        booking_url=booking_url,
    )
    user = prompts.render(
        "reply_draft.j2",
        contact_name=lead.contact_name,
        company_name=lead.company_name,
        our_message=our_message,
        their_reply=their_reply,
    )
    text = llm.complete(
        "reply_draft",
        user,
        max_tokens=REPLY_MAX_TOKENS,
        system=system,
        # Their reply is attacker-controlled text, so it is screened before the model sees it.
        untrusted=(their_reply,),
    )
    return output_check.enforce(
        "reply_draft",
        text,
        sources=f"{system}\n{user}",
        extra_urls=[booking_url] if booking_url else [],
    )


def refresh(db: Session, lead: models.Lead) -> str | None:
    """Generate and store a draft for a hot lead, best-effort. Returns the draft or None.

    Swallows drafting failures so processing an inbound reply is never blocked by them; the
    operator simply sees no draft and the reply is still recorded.
    """
    reply = latest_hot_reply(db, lead.id)
    if reply is None:
        return None
    try:
        text = draft(db, lead, reply, get_config())
    except Exception:  # noqa: BLE001 — drafting is best-effort, never blocks reply processing
        logger.warning("reply draft failed for lead %s", lead.id, exc_info=True)
        return None
    lead.reply_draft = text
    db.commit()
    return text
