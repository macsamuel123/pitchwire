"""The content calendar plan (M27): dates and headlines a person approves before writing.

"Plan" proposes the next slots: each gets a date (the configured cadence after the last
planned or written post), the next topic in the rotation, and a headline and angle from one
model call. A person edits, approves or rejects each slot. Only an approved slot is written,
either when a person clicks "Write now" or by the schedule on its date, and the draft's title
is exactly the approved headline. Editing an approved slot sends it back for approval.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from services import content, content_research, llm, prompts
from services.budget import utcnow
from services.errors import IllegalTransition, ProviderError

logger = logging.getLogger(__name__)

PROPOSED, APPROVED, REJECTED, WRITTEN = "proposed", "approved", "rejected", "written"
MAX_SLOTS = 8
HEADLINE_MAX = 120


class SlotNotFound(LookupError):
    """No such slot. Maps to HTTP 404."""


def slots(db: Session) -> list[models.ContentSlot]:
    """The plan in date order, without rejected slots."""
    return (
        db.query(models.ContentSlot)
        .filter(models.ContentSlot.status != REJECTED)
        .order_by(models.ContentSlot.due_on, models.ContentSlot.id)
        .all()
    )


def get(db: Session, slot_id: int) -> models.ContentSlot:
    slot = db.get(models.ContentSlot, slot_id)
    if slot is None:
        raise SlotNotFound(f"slot {slot_id} not found")
    return slot


def _first_date(db: Session, today: date) -> date:
    cadence = content.settings().cadence_days
    last_slot = (
        db.query(models.ContentSlot)
        .filter(models.ContentSlot.status != REJECTED)
        .order_by(models.ContentSlot.due_on.desc())
        .first()
    )
    if last_slot is not None:
        return max(today, last_slot.due_on + timedelta(days=cadence))
    latest = (
        db.query(models.ContentPost)
        .filter(models.ContentPost.status != content.REJECTED)
        .order_by(models.ContentPost.created_at.desc())
        .first()
    )
    if latest is None:
        return today
    created = latest.created_at.date()
    return max(today, created + timedelta(days=cadence))


def _topics_in_order(db: Session, count: int) -> list[str]:
    """The rotation, least recently used first, counting planned slots as uses."""
    topics = content_research.known_topics(db)
    last: dict[str, datetime] = {}
    for post in db.query(models.ContentPost).all():
        when = post.created_at.replace(tzinfo=None)
        last[post.topic] = max(last.get(post.topic, when), when)
    for slot in db.query(models.ContentSlot).filter(models.ContentSlot.status != REJECTED):
        when = datetime(slot.due_on.year, slot.due_on.month, slot.due_on.day)
        last[slot.topic] = max(last.get(slot.topic, when), when)
    order = sorted(topics, key=lambda t: (t in last, last.get(t, datetime.min)))
    return [order[i % len(order)] for i in range(count)]


def propose(db: Session, count: int = 4, today: date | None = None) -> list[models.ContentSlot]:
    """Plan ``count`` more slots with one model call. Needs a budget run scope."""
    cfg = content.settings()
    if not cfg.enabled:
        raise content.ContentDisabled("Content is off in this deployment's config")
    count = max(1, min(count, MAX_SLOTS))
    start = _first_date(db, today or utcnow().date())
    dates = [start + timedelta(days=cfg.cadence_days * i) for i in range(count)]
    topics = _topics_in_order(db, count)
    planned = [{"due_on": d.isoformat(), "topic": t} for d, t in zip(dates, topics, strict=True)]
    recent = [p.title for p in content.posts(db)[: content.RECENT_TITLES]]
    prompt = prompts.render(
        "content_plan.j2",
        company=get_config().company,
        content=cfg,
        slots=planned,
        recent_titles=recent,
    )
    db.commit()
    text = llm.complete("content_plan", prompt, max_tokens=300 * count, tier="fast")
    try:
        items = content_research._json(text).get("slots", [])
        if not isinstance(items, list) or len(items) != count:
            raise ValueError("wrong number of slots")
        pairs = [
            (str(i["headline"]).strip()[:HEADLINE_MAX], str(i.get("angle", "")).strip()[:500])
            for i in items
        ]
        if any(not h for h, _ in pairs):
            raise ValueError("empty headline")
    except (ValueError, KeyError, TypeError) as exc:
        raise ProviderError("The model's plan wasn't the expected JSON") from exc
    now = utcnow()
    created = []
    for when, topic, (headline, angle) in zip(dates, topics, pairs, strict=True):
        slot = models.ContentSlot(
            due_on=when,
            topic=topic,
            headline=headline,
            angle=angle,
            status=PROPOSED,
            created_at=now,
            updated_at=now,
        )
        db.add(slot)
        created.append(slot)
    db.commit()
    return created


def edit(db: Session, slot: models.ContentSlot, headline: str, angle: str, due_on: date) -> None:
    """A person's change. An approved slot goes back to proposed for another look."""
    headline, angle = headline.strip(), angle.strip()
    if not headline:
        raise ValueError("headline is required")
    if len(headline) > HEADLINE_MAX:
        raise ValueError(f"headline is longer than {HEADLINE_MAX} characters")
    if slot.status not in (PROPOSED, APPROVED):
        raise IllegalTransition(f"A {slot.status} slot can't be edited")
    if (headline, angle, due_on) == (slot.headline, slot.angle, slot.due_on):
        return
    slot.headline, slot.angle, slot.due_on = headline, angle, due_on
    slot.status = PROPOSED
    slot.reviewed_at = None
    slot.updated_at = utcnow()
    db.commit()


def review(db: Session, slot: models.ContentSlot, approve: bool) -> None:
    if slot.status != PROPOSED:
        raise IllegalTransition(f"Only a proposed slot can be reviewed; this one is {slot.status}")
    slot.status = APPROVED if approve else REJECTED
    slot.reviewed_at = slot.updated_at = utcnow()
    db.commit()


def write(db: Session, slot: models.ContentSlot) -> models.ContentPost:
    """Write the post for an approved slot. Needs a budget run scope."""
    if slot.status != APPROVED:
        raise IllegalTransition(f"Only an approved slot can be written; this one is {slot.status}")
    post = content.draft(db, slot.topic, headline=slot.headline, angle=slot.angle)
    slot.status = WRITTEN
    slot.post_id = post.id
    slot.updated_at = utcnow()
    db.commit()
    return post


def write_due(db: Session, now: datetime | None = None) -> models.ContentPost | None:
    """The scheduled job with plan approval on: write the earliest approved slot that is due."""
    today = (now or utcnow()).date()
    slot = (
        db.query(models.ContentSlot)
        .filter(models.ContentSlot.status == APPROVED, models.ContentSlot.due_on <= today)
        .order_by(models.ContentSlot.due_on, models.ContentSlot.id)
        .first()
    )
    if slot is None:
        return None
    return write(db, slot)


def as_dict(slot: models.ContentSlot) -> dict[str, object]:
    return {
        "id": slot.id,
        "due_on": slot.due_on,
        "topic": slot.topic,
        "headline": slot.headline,
        "angle": slot.angle,
        "status": slot.status,
        "post_id": slot.post_id,
    }
