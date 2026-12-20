"""The content calendar (M24): blog posts drafted from the config's topics.

A draft is written by one LLM call and stored as status ``draft``. Only a person moves it to
``approved`` or ``rejected``; editing a post puts it back to ``draft``. Approval is blocked
while the text contains any of the company's banned strings. An approved post can be
published to the site's own database (M25, ``services/publisher.py``) and unpublished again;
an edit to a live post leaves the last published version on the site until it is
re-approved and published.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from consultancy.schema import ContentSettings
from services import content_research, llm, prompts, publisher
from services.budget import utcnow
from services.errors import IllegalTransition, ProviderError

logger = logging.getLogger(__name__)

DRAFT, APPROVED, REJECTED, PUBLISHED = "draft", "approved", "rejected", "published"
KIND_BLOG = "blog"
RECENT_TITLES = 8
SLUG_MAX = 80

_FORMAT = re.compile(r"^\s*TITLE:\s*(.+?)\s*\nSUMMARY:\s*(.+?)\s*\n-{3,}\s*\n(.+)$", re.S)


class ContentNotFound(LookupError):
    """No such post. Maps to HTTP 404."""


class ContentDisabled(RuntimeError):
    """Content is off in this deployment's config. Maps to HTTP 409."""


def settings() -> ContentSettings:
    return get_config().company.content


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


# ── Reading ───────────────────────────────────────────────────────────────────


def posts(db: Session) -> list[models.ContentPost]:
    return db.query(models.ContentPost).order_by(models.ContentPost.id.desc()).all()


def get(db: Session, post_id: int) -> models.ContentPost:
    post = db.get(models.ContentPost, post_id)
    if post is None:
        raise ContentNotFound(f"post {post_id} not found")
    return post


def next_due_at(db: Session) -> datetime | None:
    """When the next scheduled draft is due: now if there's no live post yet.

    With plan approval on, the date of the earliest approved slot not yet written (or None)."""
    cfg = settings()
    if not cfg.enabled:
        return None
    if cfg.require_plan_approval:
        slot = (
            db.query(models.ContentSlot)
            .filter(models.ContentSlot.status == "approved")
            .order_by(models.ContentSlot.due_on, models.ContentSlot.id)
            .first()
        )
        if slot is None:
            return None
        return datetime(slot.due_on.year, slot.due_on.month, slot.due_on.day, tzinfo=timezone.utc)
    latest = (
        db.query(models.ContentPost)
        .filter(models.ContentPost.status != REJECTED)
        .order_by(models.ContentPost.created_at.desc())
        .first()
    )
    if latest is None:
        return utcnow()
    return _aware(latest.created_at) + timedelta(days=cfg.cadence_days)


def next_topic(db: Session) -> str:
    """The topic used least recently (never-used first): config topics, then accepted ones."""
    topics = content_research.known_topics(db)
    last_used: dict[str, datetime] = {}
    for post in db.query(models.ContentPost).all():
        when = _aware(post.created_at)
        if post.topic not in last_used or when > last_used[post.topic]:
            last_used[post.topic] = when
    never = [t for t in topics if t not in last_used]
    if never:
        return never[0]
    return min(topics, key=lambda t: last_used[t])


# ── Drafting ──────────────────────────────────────────────────────────────────


@dataclass
class Parsed:
    title: str
    summary: str
    body: str


def parse(text: str) -> Parsed:
    """Split the model's reply into title, summary and body; anything else is a provider error."""
    match = _FORMAT.match(text.strip())
    if not match:
        raise ProviderError("The model's draft wasn't in the expected TITLE/SUMMARY/--- format")
    title, summary, body = (part.strip() for part in match.groups())
    if not title or not summary or not body:
        raise ProviderError("The model's draft had an empty title, summary or body")
    return Parsed(title=title[:200], summary=summary, body=body)


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:SLUG_MAX].strip("-") or "post"


def _unique_slug(db: Session, title: str, exclude_id: int | None = None) -> str:
    base = slugify(title)
    slug, n = base, 2
    while True:
        query = db.query(models.ContentPost.id).filter(models.ContentPost.slug == slug)
        if exclude_id is not None:
            query = query.filter(models.ContentPost.id != exclude_id)
        if query.first() is None:
            return slug
        slug, n = f"{base}-{n}", n + 1


def warnings_for(*texts: str) -> list[str]:
    """The company's banned strings that appear in the text (case-insensitive)."""
    haystack = "\n".join(texts).lower()
    return [term for term in get_config().company.banned_strings if term.lower() in haystack]


def draft(
    db: Session, topic: str | None = None, *, headline: str = "", angle: str = ""
) -> models.ContentPost:
    """Write one blog draft. Needs a budget run scope (it is an LLM call).

    With an approved ``headline`` (M27), the post's title is exactly that headline."""
    cfg = settings()
    if not cfg.enabled:
        raise ContentDisabled("Content is off in this deployment's config")
    chosen = (topic or "").strip() or next_topic(db)
    recent = [p.title for p in posts(db)[:RECENT_TITLES]]
    prompt = prompts.render(
        "content_blog.j2",
        company=get_config().company,
        content=cfg,
        topic=chosen,
        recent_titles=recent,
        headline=headline,
        angle=angle,
    )
    db.commit()  # release any read transaction before the LLM call (SQLite single writer)
    text = llm.complete("content_blog", prompt, max_tokens=cfg.length_words * 3)
    parsed = parse(text)
    if headline:
        parsed.title = headline
    now = utcnow()
    for _ in range(3):
        post = models.ContentPost(
            kind=KIND_BLOG,
            status=DRAFT,
            topic=chosen,
            title=parsed.title,
            slug=_unique_slug(db, parsed.title),
            summary=parsed.summary,
            body_markdown=parsed.body,
            warnings=warnings_for(parsed.title, parsed.summary, parsed.body),
            created_at=now,
            updated_at=now,
        )
        db.add(post)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()  # another draft took the slug first; pick the next one
            continue
        db.refresh(post)
        if cfg.verify:
            run_check(db, post)
        return post
    raise ProviderError("Could not find a free slug for the draft")


def run_check(db: Session, post: models.ContentPost) -> None:
    """Run the M26 check on the post's current text and store what it found."""
    db.commit()
    post.checks = content_research.check(post.title, post.summary, post.body_markdown)
    db.commit()


# ── Review ────────────────────────────────────────────────────────────────────


def update(db: Session, post: models.ContentPost, title: str, summary: str, body: str) -> None:
    """Save a person's edits. Any change puts the post back to draft for another review."""
    title, summary, body = title.strip(), summary.strip(), body.strip()
    if not title or not summary or not body:
        raise ValueError("title, summary and body are all required")
    if post.status == REJECTED:
        raise IllegalTransition("A rejected post can't be edited; draft a new one")
    changed = (title, summary, body) != (post.title, post.summary, post.body_markdown)
    if not changed:
        return
    if title != post.title:
        post.slug = _unique_slug(db, title, exclude_id=post.id)
    post.title, post.summary, post.body_markdown = title, summary, body
    post.warnings = warnings_for(title, summary, body)
    post.checks = None  # the old checks were for the old text
    post.status = DRAFT
    post.reviewed_at = None
    post.updated_at = utcnow()
    db.commit()


def approve(db: Session, post: models.ContentPost) -> None:
    if post.status != DRAFT:
        raise IllegalTransition(f"Only a draft can be approved; this post is {post.status}")
    post.warnings = warnings_for(post.title, post.summary, post.body_markdown)
    if post.warnings:
        db.commit()
        raise IllegalTransition(
            "Remove the flagged phrases before approving: " + ", ".join(post.warnings)
        )
    post.status = APPROVED
    post.reviewed_at = post.updated_at = utcnow()
    db.commit()


def reject(db: Session, post: models.ContentPost) -> None:
    if post.status != DRAFT:
        raise IllegalTransition(f"Only a draft can be rejected; this post is {post.status}")
    post.status = REJECTED
    post.reviewed_at = post.updated_at = utcnow()
    db.commit()


# ── Publishing (M25) ──────────────────────────────────────────────────────────


def publish_enabled() -> bool:
    return settings().publish.enabled


def _url_for(slug: str) -> str | None:
    template = settings().publish.url_template
    return template.replace("{slug}", slug) if template else None


def publish(db: Session, post: models.ContentPost) -> None:
    """Make an approved post live on the site. Re-publishing replaces the live version."""
    cfg = settings().publish
    if not cfg.enabled:
        raise publisher.PublishNotConfigured("Publishing is off in this deployment's config")
    if post.status != APPROVED:
        raise IllegalTransition(
            f"Only an approved post can be published; this post is {post.status}"
        )
    now = utcnow()
    db.commit()  # release the read transaction before the network call
    publisher.upsert(
        cfg.table,
        slug=post.slug,
        title=post.title,
        summary=post.summary,
        body_markdown=post.body_markdown,
        published_at=_aware(post.published_at) if post.published_at else now,
        updated_at=now,
        replaces_slug=post.published_slug,
    )
    post.published_at = post.published_at or now
    post.published_slug = post.slug
    post.published_url = _url_for(post.slug)
    post.status = PUBLISHED
    post.updated_at = now
    db.commit()


def unpublish(db: Session, post: models.ContentPost) -> None:
    """Take the live version off the site. A published post goes back to approved."""
    if not post.published_slug:
        raise IllegalTransition("This post isn't live on the site")
    db.commit()
    publisher.remove(settings().publish.table, post.published_slug)
    post.published_at = post.published_slug = post.published_url = None
    if post.status == PUBLISHED:
        post.status = APPROVED
    post.updated_at = utcnow()
    db.commit()


# ── Schedule ──────────────────────────────────────────────────────────────────


def run(db: Session, now: datetime | None = None) -> models.ContentPost | None:
    """The scheduled job: draft one post if one is due. Needs a budget run scope.

    With ``require_plan_approval`` (M27) only an approved calendar slot is ever written."""
    if settings().enabled and settings().require_plan_approval:
        from services import content_plan

        return content_plan.write_due(db, now)
    due = next_due_at(db)
    if due is None or _aware(due) > (now or utcnow()):
        return None
    return draft(db)


def as_dict(post: models.ContentPost) -> dict[str, object]:
    return {
        "id": post.id,
        "kind": post.kind,
        "status": post.status,
        "topic": post.topic,
        "title": post.title,
        "slug": post.slug,
        "summary": post.summary,
        "body_markdown": post.body_markdown,
        "warnings": list(post.warnings or []),
        "created_at": post.created_at,
        "updated_at": post.updated_at,
        "reviewed_at": post.reviewed_at,
        "live": post.published_slug is not None,
        "checks": post.checks,
        "published_at": post.published_at,
        "published_url": post.published_url,
    }
