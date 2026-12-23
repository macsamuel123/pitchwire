"""Social posts from approved blog posts (M28).

A person asks for a social post from an approved or published blog post. One model call
writes the text; the blog's live link is appended exactly when there is one. The social post
is approved separately, then posted through one posting service to the platforms in
``company.yaml`` ``content.social.platforms``, which the company has linked there: Upload-Post
when the workspace has saved its key (M51; posts to a person's own LinkedIn profile, or to a
company page when a page ID is set), otherwise Ayrshare.

Posting claims the row first (approved -> posting, compare-and-set), so a double click or a
retry can't post twice. A failure is recorded as ``failed`` with the reason, and a person can
try again; an unclear outcome (a timeout) says to check the networks before retrying.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session

import models
import runtime
from consultancy.loader import get_config
from services import content, credentials, llm, paid_api, prompts
from services.budget import utcnow
from services.errors import IllegalTransition, ProviderError

logger = logging.getLogger(__name__)

PROVIDER = "ayrshare"
POST_URL = "https://api.ayrshare.com/api/post"
UPLOAD_POST = "upload_post"
UPLOAD_POST_URL = "https://api.upload-post.com/api/upload_text"
# Upload-Post's platform names, where they differ from ours.
UPLOAD_POST_PLATFORMS = {"twitter": "x"}
DRAFT, APPROVED, REJECTED, POSTING, POSTED, FAILED = (
    "draft",
    "approved",
    "rejected",
    "posting",
    "posted",
    "failed",
)
X_LIMIT = 280
DEFAULT_LIMIT = 2000


class SocialDisabled(RuntimeError):
    """Social posting is off or has no key. Maps to HTTP 409."""


class SocialNotFound(LookupError):
    """No such social post. Maps to HTTP 404."""


def settings():  # type: ignore[no-untyped-def]
    return get_config().company.content.social


def max_chars(platforms: list[str]) -> int:
    return X_LIMIT if "twitter" in platforms else DEFAULT_LIMIT


def warnings_for(text: str, platforms: list[str]) -> list[str]:
    found = content.warnings_for(text)
    limit = max_chars(platforms)
    if len(text) > limit:
        found.append(f"longer than {limit} characters")
    return found


def for_post(db: Session, post_id: int) -> list[models.SocialPost]:
    return (
        db.query(models.SocialPost)
        .filter(models.SocialPost.content_post_id == post_id)
        .order_by(models.SocialPost.id.desc())
        .all()
    )


def get(db: Session, social_id: int) -> models.SocialPost:
    row = db.get(models.SocialPost, social_id)
    if row is None:
        raise SocialNotFound(f"social post {social_id} not found")
    return row


def draft(db: Session, post: models.ContentPost) -> models.SocialPost:
    """Write a social post for an approved or published blog post. Needs a run scope."""
    cfg = settings()
    if not get_config().company.content.enabled or not cfg.enabled:
        raise SocialDisabled("Social posting is off in this deployment's config")
    if post.status not in (content.APPROVED, content.PUBLISHED):
        raise IllegalTransition("Approve the blog post before making social posts from it")
    platforms = list(cfg.platforms)
    link = post.published_url if post.published_slug else None
    limit = max_chars(platforms) - (len(link) + 2 if link else 0)
    prompt = prompts.render(
        "content_social.j2",
        company=get_config().company,
        title=post.title,
        summary=post.summary,
        body=post.body_markdown,
        platforms=platforms,
        max_chars=limit,
        has_link=bool(link),
    )
    db.commit()
    text = llm.complete("content_social", prompt, max_tokens=500, tier="fast").strip()
    if not text:
        raise ProviderError("The model returned an empty social post")
    if link:
        text = f"{text}\n\n{link}"
    now = utcnow()
    row = models.SocialPost(
        content_post_id=post.id,
        text=text,
        platforms=platforms,
        status=DRAFT,
        warnings=warnings_for(text, platforms),
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    return row


def edit(db: Session, row: models.SocialPost, text: str) -> None:
    text = text.strip()
    if not text:
        raise ValueError("text is required")
    if row.status not in (DRAFT, APPROVED, FAILED):
        raise IllegalTransition(f"A {row.status} social post can't be edited")
    if text == row.text:
        return
    row.text = text
    row.warnings = warnings_for(text, row.platforms)
    row.status = DRAFT
    row.error = None
    row.updated_at = utcnow()
    db.commit()


def review(db: Session, row: models.SocialPost, approve: bool) -> None:
    if row.status != DRAFT:
        raise IllegalTransition(f"Only a draft can be reviewed; this one is {row.status}")
    if approve:
        row.warnings = warnings_for(row.text, row.platforms)
        if row.warnings:
            db.commit()
            raise IllegalTransition("Fix these before approving: " + ", ".join(row.warnings))
    row.status = APPROVED if approve else REJECTED
    row.updated_at = utcnow()
    db.commit()


def _claim(db: Session, row: models.SocialPost) -> bool:
    """approved|failed -> posting, atomically. False when someone else got there first."""
    result = db.execute(
        update(models.SocialPost)
        .where(
            models.SocialPost.id == row.id,
            models.SocialPost.status.in_([APPROVED, FAILED]),
        )
        .values(status=POSTING, updated_at=utcnow())
    )
    db.commit()
    db.refresh(row)
    return bool(result.rowcount)  # type: ignore[attr-defined]


def provider() -> str:
    """Which posting service this workspace uses: Upload-Post once its key is saved."""
    return UPLOAD_POST if credentials.get("UPLOAD_POST_API_KEY") else PROVIDER


def post(db: Session, row: models.SocialPost) -> None:
    """Post an approved social post. A failed one may be retried. Needs a run scope."""
    if not settings().enabled:
        raise SocialDisabled("Social posting is off in this deployment's config")
    if provider() == UPLOAD_POST:
        _post_upload_post(db, row)
        return
    key = credentials.get("AYRSHARE_API_KEY")
    if not key and not runtime.fake_providers():
        raise SocialDisabled("Set AYRSHARE_API_KEY to post to social networks")
    if row.status not in (APPROVED, FAILED):
        raise IllegalTransition(f"Only an approved post can go out; this one is {row.status}")
    if warnings_for(row.text, row.platforms):
        raise IllegalTransition("This post has unresolved warnings; edit it first")
    if not _claim(db, row):
        raise IllegalTransition("This post is already being posted")
    headers = {"Authorization": f"Bearer {key}"}
    profile = credentials.get("AYRSHARE_PROFILE_KEY")
    if profile:
        headers["Profile-Key"] = profile
    body = {"post": row.text, "platforms": list(row.platforms)}
    try:
        response = asyncio.run(
            paid_api.request(
                PROVIDER, paid_api.PUBLISH, "POST", POST_URL, json=body, headers=headers, timeout=30
            )
        )
    except paid_api.TimeoutError_:
        _fail(db, row, "No answer from the posting service. Check the networks before retrying.")
        raise ProviderError("The posting service didn't answer in time") from None
    except paid_api.NetworkError as exc:
        _fail(db, row, f"Couldn't reach the posting service ({type(exc).__name__}).")
        raise ProviderError("Couldn't reach the posting service") from exc
    except Exception:
        _fail(db, row, "Posting was stopped before anything was sent.")
        raise
    data: dict[str, Any] = {}
    try:
        data = response.json()
    except ValueError:
        pass
    results = [r for r in data.get("postIds", []) if isinstance(r, dict)]
    if response.status_code >= 400 or data.get("status") != "success":
        reason = _reason(data) or f"HTTP {response.status_code}"
        row.results = results or None
        _fail(db, row, f"The posting service refused it: {reason}")
        raise ProviderError(f"The posting service refused the post: {reason}")
    row.status = POSTED
    row.provider_post_id = str(data.get("id", ""))[:200] or None
    row.results = [
        {
            "platform": str(r.get("platform", "")),
            "status": str(r.get("status", "")),
            "url": str(r.get("postUrl", "")) or None,
        }
        for r in results
    ]
    row.error = None
    row.posted_at = row.updated_at = utcnow()
    db.commit()


def _post_upload_post(db: Session, row: models.SocialPost) -> None:
    """Post through Upload-Post (M51). Without a LinkedIn page ID it posts to the profile
    owner's own LinkedIn; with one, to that company page."""
    key = credentials.get("UPLOAD_POST_API_KEY")
    user = credentials.get("UPLOAD_POST_USER")
    if not user:
        raise SocialDisabled("Set the Upload-Post profile name in Settings → Connections")
    if row.status not in (APPROVED, FAILED):
        raise IllegalTransition(f"Only an approved post can go out; this one is {row.status}")
    if warnings_for(row.text, row.platforms):
        raise IllegalTransition("This post has unresolved warnings; edit it first")
    if not _claim(db, row):
        raise IllegalTransition("This post is already being posted")
    platforms = [UPLOAD_POST_PLATFORMS.get(p, p) for p in row.platforms]
    body: dict[str, Any] = {"user": user, "platform": platforms, "title": row.text}
    page = credentials.get("UPLOAD_POST_LINKEDIN_PAGE_ID")
    if "linkedin" in platforms:
        body["target_linkedin_page_id"] = page or "personal"
    # One key per claim: a network retry inside one attempt can't post twice.
    claimed = int(row.updated_at.timestamp())
    headers = {
        "Authorization": f"Apikey {key}",
        "Idempotency-Key": f"pitchwire-social-{row.workspace_id}-{row.id}-{claimed}",
    }
    try:
        response = asyncio.run(
            paid_api.request(
                UPLOAD_POST,
                paid_api.PUBLISH,
                "POST",
                UPLOAD_POST_URL,
                json=body,
                headers=headers,
                timeout=60,
            )
        )
    except paid_api.TimeoutError_:
        _fail(db, row, "No answer from the posting service. Check the networks before retrying.")
        raise ProviderError("The posting service didn't answer in time") from None
    except paid_api.NetworkError as exc:
        _fail(db, row, f"Couldn't reach the posting service ({type(exc).__name__}).")
        raise ProviderError("Couldn't reach the posting service") from exc
    except Exception:
        _fail(db, row, "Posting was stopped before anything was sent.")
        raise
    data: dict[str, Any] = {}
    try:
        data = response.json()
    except ValueError:
        pass
    raw = data.get("results") if isinstance(data.get("results"), dict) else {}
    results = [
        {
            "platform": "twitter" if name == "x" else str(name),
            "status": "skipped"
            if r.get("skipped")
            else ("success" if r.get("success") else "error"),
            "url": str(r.get("url") or "") or None,
            **(
                {"error": str(r.get("error") or r.get("skip_reason"))[:300]}
                if not r.get("success")
                else {}
            ),
        }
        for name, r in (raw or {}).items()
        if isinstance(r, dict)
    ]
    posted = [r for r in results if r["status"] == "success"]
    if response.status_code >= 400 or not data.get("success") or not posted:
        reason = (
            str(data.get("message") or data.get("error") or "")[:300]
            or next((str(r["error"]) for r in results if r.get("error")), "")
            or f"HTTP {response.status_code}"
        )
        row.results = results or None
        _fail(db, row, f"The posting service refused it: {reason}")
        raise ProviderError(f"The posting service refused the post: {reason}")
    row.status = POSTED
    row.provider_post_id = str(data.get("request_id") or "")[:200] or None
    row.results = results
    row.error = None
    row.posted_at = row.updated_at = utcnow()
    db.commit()


def _reason(data: dict[str, Any]) -> str:
    errors = data.get("errors")
    if isinstance(errors, list) and errors:
        first = errors[0]
        if isinstance(first, dict):
            return str(first.get("message") or first.get("code") or "")[:300]
    return str(data.get("message", ""))[:300]


def _fail(db: Session, row: models.SocialPost, message: str) -> None:
    row.status = FAILED
    row.error = message
    row.updated_at = utcnow()
    db.commit()
    logger.warning("Social post %s failed: %s", row.id, message)


def as_dict(row: models.SocialPost) -> dict[str, object]:
    return {
        "id": row.id,
        "content_post_id": row.content_post_id,
        "text": row.text,
        "platforms": list(row.platforms),
        "status": row.status,
        "warnings": list(row.warnings or []),
        "results": row.results,
        "error": row.error,
        "max_chars": max_chars(list(row.platforms)),
        "created_at": row.created_at,
        "posted_at": row.posted_at,
    }
