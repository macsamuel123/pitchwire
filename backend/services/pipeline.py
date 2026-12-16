"""The per-lead pipeline: search → noise gate → score → contact → pitch + deck (M14).

Each stage's progress is a ``lead_stages`` row: ``pending|done|skipped|failed``. A provider
failure marks only that stage ``failed`` (with the reason) and the pipeline moves on, so one
outage never loses the lead. A failed or skipped stage can be retried on its own.

A tripped budget cap marks the running stage ``failed`` and stops the pipeline (BudgetExceeded is
re-raised); nothing retries automatically.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from services import (
    budget,
    contact_finder,
    deck_generator,
    email_verifier,
    lead_status,
    matcher,
    pitch_generator,
    providers,
    scorer,
)
from services.errors import ProviderError

logger = logging.getLogger(__name__)

STAGES = ("search", "noise_gate", "scoring", "contact", "pitch")
RETRYABLE = ("scoring", "contact", "pitch")
STATUSES = ("pending", "done", "skipped", "failed")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def set_stage(db: Session, lead_id: int, stage: str, status: str, error: str | None = None) -> None:
    scorer.set_stage(db, lead_id, stage, status, error)


def init_stages(db: Session, lead: models.Lead, done: tuple[str, ...] = ()) -> None:
    """A row per stage for a new lead: the given stages done, the rest pending."""
    for stage in STAGES:
        set_stage(db, lead.id, stage, "done" if stage in done else "pending")


def stages(db: Session, lead_id: int) -> list[dict[str, Any]]:
    """Every stage in pipeline order; a stage with no row yet is pending."""
    rows = {
        row.stage: row
        for row in db.execute(
            select(models.LeadStage).where(models.LeadStage.lead_id == lead_id)
        ).scalars()
    }
    result = []
    for stage in STAGES:
        row = rows.get(stage)
        result.append(
            {
                "stage": stage,
                "status": row.status if row else "pending",
                "error": row.error if row else None,
                "updated_at": row.updated_at if row else None,
                "retryable": stage in RETRYABLE,
            }
        )
    return result


# ── Stages ────────────────────────────────────────────────────────────────────


def _scoring(db: Session, lead: models.Lead) -> None:
    scorer.score(db, lead)  # records its own stage status; never raises except BudgetExceeded


async def _verify(db: Session, lead: models.Lead) -> None:
    """Check the contact's address (M20). A failure leaves it unknown; the send gate decides."""
    if not lead.contact_email:
        return
    try:
        await email_verifier.verify(db, lead.contact_email)
    except ProviderError as exc:
        logger.warning("Could not verify the contact of lead %s: %s", lead.id, exc)


# Contacts that came with the lead: an import row or a hand-entered lead.
_PROVIDED_SOURCES = ("import", "manual")


async def _contact(db: Session, lead: models.Lead) -> None:
    provided = db.execute(
        select(models.ContactIntel).where(models.ContactIntel.lead_id == lead.id)
    ).scalar_one_or_none()
    if lead.contact_email and provided is not None and provided.source in _PROVIDED_SOURCES:
        await _verify(db, lead)
        set_stage(db, lead.id, "contact", "done", f"Contact provided ({provided.source})")
        return
    if not contact_finder.enrichment_configured():
        set_stage(db, lead.id, "contact", "skipped", "No enrichment provider keys are set")
        return
    db.commit()  # release the read transaction before paid calls write usage rows
    try:
        data = await contact_finder.find_contact(lead.company_domain or "", lead.company_name)
    except ProviderError as exc:
        set_stage(db, lead.id, "contact", "failed", str(exc))
        return
    if not data:
        set_stage(db, lead.id, "contact", "skipped", "No contact found")
        return

    existing = db.execute(
        select(models.ContactIntel).where(models.ContactIntel.lead_id == lead.id)
    ).scalar_one_or_none()
    fields = {k: v for k, v in data.items() if hasattr(models.ContactIntel, k)}
    if existing is None:
        db.add(models.ContactIntel(lead_id=lead.id, enriched_at=_now(), **fields))
    else:
        for key, value in fields.items():
            setattr(existing, key, value)
        existing.enriched_at = _now()
    name = f"{data.get('first_name') or ''} {data.get('last_name') or ''}".strip()
    lead.contact_name = name or lead.contact_name
    lead.contact_email = data.get("email") or lead.contact_email
    lead.contact_title = data.get("title") or lead.contact_title
    db.commit()
    await _verify(db, lead)
    set_stage(db, lead.id, "contact", "done")


def _pitch(db: Session, lead: models.Lead) -> None:
    matches = [m.for_prompt() for m in matcher.match(db, lead)]
    db.commit()
    try:
        text = pitch_generator.generate(lead, matches)
    except ProviderError as exc:
        set_stage(db, lead.id, "pitch", "failed", f"Pitch: {exc}")
        return
    deck_url, deck_error = deck_generator.generate(lead, matches)

    lead.draft_pitch_text = text
    lead_status.reset_to_draft(db, lead, "Pitch and deck regenerated")
    db.add(
        models.PitchDeck(
            lead_id=lead.id,
            provider="claude",
            title=f"{lead.company_name} · proposal from {get_config().company.name}",
            status=models.DeckStatus.READY if deck_url else models.DeckStatus.FAILED,
            deck_url=deck_url,
            error_message=deck_error,
            completed_at=_now() if deck_url else None,
        )
    )
    lead.updated_at = _now()
    db.commit()
    if deck_url:
        set_stage(db, lead.id, "pitch", "done")
    else:
        set_stage(db, lead.id, "pitch", "failed", f"Deck: {deck_error}")


async def run_stage(db: Session, lead: models.Lead, stage: str) -> str:
    """Run one retryable stage and return its new status. Needs a run scope."""
    if stage not in RETRYABLE:
        raise ValueError(f"{stage!r} can't be run on its own")
    try:
        if stage == "scoring":
            _scoring(db, lead)
        elif stage == "contact":
            await _contact(db, lead)
        else:
            _pitch(db, lead)
    except budget.BudgetExceeded as exc:
        db.rollback()
        set_stage(db, lead.id, stage, "failed", f"Budget cap reached: {exc.cap}")
        raise
    except providers.ProviderNotAllowed as exc:  # logged at ERROR by ensure_allowed
        db.rollback()
        set_stage(db, lead.id, stage, "failed", str(exc))
    except Exception as exc:  # an unexpected bug in one stage must not lose the lead
        logger.exception("Stage %s failed for lead %s", stage, lead.id)
        db.rollback()
        set_stage(db, lead.id, stage, "failed", f"Unexpected error: {type(exc).__name__}")
    db.refresh(lead)
    row = db.execute(
        select(models.LeadStage).where(
            models.LeadStage.lead_id == lead.id, models.LeadStage.stage == stage
        )
    ).scalar_one()
    return row.status


async def run_pipeline(db: Session, lead: models.Lead) -> dict[str, str]:
    """Run scoring, contact and pitch for a lead that passed search and the noise gate."""
    return {stage: await run_stage(db, lead, stage) for stage in RETRYABLE}
