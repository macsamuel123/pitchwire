"""Topic proposals and draft checks for the content calendar (M26).

Topic proposals: the configured web searches run through ``paid_api`` (capped and recorded),
and one model call reads the results and suggests topics. Search results are data: the model
only proposes, and a person accepts or rejects every proposal before it joins the rotation.

Draft checks: a second model pass lists unsupported claims, possibly invented customers and
overpromises in a draft, so the reviewer sees them next to the text. Checks never block
approval; banned strings do (M24).
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from sqlalchemy.orm import Session

import models
import runtime
from consultancy.loader import get_config
from services import credentials, llm, paid_api, prompts
from services.budget import BudgetExceeded, utcnow
from services.errors import IllegalTransition, ProviderError

logger = logging.getLogger(__name__)

SEARCH_URL = "https://serpapi.com/search.json"
RESULTS_PER_QUERY = 5
CHECK_KINDS = ("unsupported_claim", "invented_customer", "overpromise")
PROPOSED, ACCEPTED, REJECTED = "proposed", "accepted", "rejected"
CHECK_FAILED = {
    "kind": "check_failed",
    "quote": "",
    "note": "The automatic check didn't run. Read the claims carefully.",
}


class ResearchDisabled(RuntimeError):
    """Topic research is off or has no search key. Maps to HTTP 409."""


class TopicNotFound(LookupError):
    """No such topic proposal. Maps to HTTP 404."""


def _json(text: str) -> dict[str, Any]:
    """Parse the model's JSON reply, tolerating a code fence around it."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned[cleaned.find("{") :] if "{" in cleaned else cleaned
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object")
    data = json.loads(cleaned[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("not an object")
    return data


# ── Topics ────────────────────────────────────────────────────────────────────


def known_topics(db: Session) -> list[str]:
    """Config topics, then accepted proposals, without case-insensitive duplicates."""
    seen: set[str] = set()
    out: list[str] = []
    accepted = (
        db.query(models.ContentTopic)
        .filter(models.ContentTopic.status == ACCEPTED)
        .order_by(models.ContentTopic.id)
        .all()
    )
    for topic in [*get_config().company.content.topics, *(t.topic for t in accepted)]:
        if topic.lower() not in seen:
            seen.add(topic.lower())
            out.append(topic)
    return out


def proposals(db: Session) -> list[models.ContentTopic]:
    return (
        db.query(models.ContentTopic)
        .filter(models.ContentTopic.status == PROPOSED)
        .order_by(models.ContentTopic.id.desc())
        .all()
    )


async def _search(query: str) -> list[dict[str, str]]:
    response = await paid_api.request(
        "serpapi",
        paid_api.SEARCH,
        "GET",
        SEARCH_URL,
        timeout=20,
        params={
            "engine": "google",
            "q": query[:200],
            "num": RESULTS_PER_QUERY,
            "api_key": credentials.get("SERPAPI_KEY"),
        },
    )
    if response.status_code >= 400:
        logger.warning("Topic search failed with HTTP %s", response.status_code)
        return []
    try:
        organic = response.json().get("organic_results", [])[:RESULTS_PER_QUERY]
    except ValueError:
        return []
    results = []
    for item in organic:
        url = str(item.get("link", ""))
        if url.startswith(("http://", "https://")):
            results.append(
                {
                    "title": str(item.get("title", ""))[:200],
                    "url": url[:500],
                    "snippet": str(item.get("snippet", ""))[:300],
                }
            )
    return results


def propose(db: Session) -> list[models.ContentTopic]:
    """Search, then ask the model for new topics. Needs a budget run scope."""
    content = get_config().company.content
    cfg = content.research
    if not content.enabled or not cfg.enabled:
        raise ResearchDisabled("Topic research is off in this deployment's config")
    if not credentials.get("SERPAPI_KEY") and not runtime.fake_providers():
        raise ResearchDisabled("Set SERPAPI_KEY to research topics")

    async def gather() -> list[dict[str, str]]:
        found: list[dict[str, str]] = []
        for query in cfg.queries:  # one at a time: each call is capped and recorded
            found.extend(await _search(query))
        return found

    results = asyncio.run(gather())
    existing = known_topics(db) + [t.topic for t in proposals(db)]
    prompt = prompts.render(
        "content_topics.j2",
        company=get_config().company,
        content=content,
        existing=existing,
        results=results,
        count=cfg.proposals_per_run,
    )
    db.commit()
    text = llm.complete(
        "content_topics",
        prompt,
        max_tokens=1200,
        tier="fast",
        untrusted=[" ".join(str(v) for v in r.values()) for r in results],
    )
    try:
        items = _json(text).get("topics", [])
        if not isinstance(items, list):
            raise ValueError("topics is not a list")
    except ValueError as exc:
        raise ProviderError("The model's topic list wasn't valid JSON") from exc
    urls = {r["url"] for r in results}
    seen = {t.lower() for t in existing}
    now = utcnow()
    created: list[models.ContentTopic] = []
    for item in items[: cfg.proposals_per_run]:
        if not isinstance(item, dict):
            continue
        topic = str(item.get("topic", "")).strip()[:200]
        if not topic or topic.lower() in seen:
            continue
        seen.add(topic.lower())
        source = item.get("source_url")
        row = models.ContentTopic(
            topic=topic,
            reason=str(item.get("reason", "")).strip()[:500],
            source_url=source if isinstance(source, str) and source in urls else None,
            status=PROPOSED,
            created_at=now,
        )
        db.add(row)
        created.append(row)
    db.commit()
    return created


def review_topic(db: Session, topic_id: int, accept: bool) -> models.ContentTopic:
    row = db.get(models.ContentTopic, topic_id)
    if row is None:
        raise TopicNotFound(f"topic {topic_id} not found")
    if row.status != PROPOSED:
        raise IllegalTransition(f"This topic was already {row.status}")
    row.status = ACCEPTED if accept else REJECTED
    row.reviewed_at = utcnow()
    db.commit()
    return row


def topic_dict(row: models.ContentTopic) -> dict[str, object]:
    return {
        "id": row.id,
        "topic": row.topic,
        "reason": row.reason,
        "source_url": row.source_url,
        "status": row.status,
        "created_at": row.created_at,
    }


# ── Checks ────────────────────────────────────────────────────────────────────


def check(title: str, summary: str, body: str) -> list[dict[str, str]]:
    """List problems in a draft. A failed check returns one ``check_failed`` item instead.

    Needs a budget run scope; a tripped cap still raises."""
    prompt = prompts.render(
        "content_verify.j2", company=get_config().company, title=title, summary=summary, body=body
    )
    try:
        text = llm.complete("content_verify", prompt, max_tokens=800, tier="fast")
        issues = _json(text).get("issues", [])
        if not isinstance(issues, list):
            raise ValueError("issues is not a list")
    except BudgetExceeded:
        raise
    except (ProviderError, ValueError) as exc:
        logger.warning("Draft check failed: %s", type(exc).__name__)
        return [dict(CHECK_FAILED)]
    out = []
    for issue in issues[:20]:
        if not isinstance(issue, dict) or issue.get("kind") not in CHECK_KINDS:
            continue
        out.append(
            {
                "kind": str(issue["kind"]),
                "quote": str(issue.get("quote", ""))[:200],
                "note": str(issue.get("note", ""))[:300],
            }
        )
    return out
