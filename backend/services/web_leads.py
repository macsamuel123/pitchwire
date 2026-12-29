"""Web search lanes (M60): weekly searches that turn web results into leads.

Each lane in ``signals.yaml`` ``web_search.lanes`` has a few search queries and a kind of lead:
``contract`` (a contract role to take on) or ``outreach`` (a company to reach out to). A run:

1. searches the web (SerpApi Google, through ``paid_api`` so call caps apply), keeping only
   results from the lane's time window;
2. screens every result with the security screen and drops the ones that read like
   instructions, so one bad page can't hold the whole lane;
3. asks the model (``feature="web_leads"``, the fast tier, so a cheaper or open model can take
   it over later) which results are leads. The model only answers with result numbers; the link
   always comes from the search results, so it can't invent or redirect one;
4. checks the reply in code, then hands each lead to the job search's ``process_job`` with the
   lane's engagement, so duplicates, the noise gate, scoring and the pitch draft work as for
   any posting.

Nothing is sent: every lead is a DRAFT a person reviews.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

import db as app_db
import models
from consultancy.loader import get_config
from consultancy.schema import WebLane
from services import budget, credentials, guard, job_searcher, llm, paid_api, pipeline, prompts
from services.errors import ProviderError

logger = logging.getLogger(__name__)

SEARCH_URL = "https://serpapi.com/search.json"
FEATURE = "web_leads"
MAX_TOKENS = 1500
SOURCE = "web_search"
RUN_NAMES = ("api:web_leads_run", "cron:web_leads")


class LaneError(ValueError):
    """The lanes can't run: web search is off, a lane key is unknown, or SerpApi has no key."""


class FoundLead(BaseModel):
    n: int = Field(ge=1)
    company: str = Field(min_length=1, max_length=255)
    company_domain: str = ""
    role: str = ""
    location: str = ""
    rate: str = ""
    reason: str = ""


@dataclass
class LaneResult:
    key: str
    searched: int = 0
    results: int = 0
    screened_out: int = 0
    proposed: int = 0
    counts: dict[str, int] = field(default_factory=dict)


def _tbs(days: int) -> str:
    """Google's time filter for the lane's window: past day, week, month or year."""
    if days <= 1:
        return "qdr:d"
    if days <= 7:
        return "qdr:w"
    if days <= 31:
        return "qdr:m"
    return "qdr:y"


async def _search(query: str, lane: WebLane, per_query: int) -> list[dict[str, str]]:
    response = await paid_api.request(
        "serpapi",
        paid_api.SEARCH,
        "GET",
        SEARCH_URL,
        timeout=20,
        params={
            "engine": "google",
            "q": query[:200],
            "num": per_query,
            "tbs": _tbs(lane.max_age_days),
            "api_key": credentials.get("SERPAPI_KEY"),
        },
    )
    if response.status_code >= 400:
        logger.warning("Web search for lane %s failed with HTTP %s", lane.key, response.status_code)
        return []
    try:
        organic = response.json().get("organic_results", [])[:per_query]
    except ValueError:
        return []
    found = []
    for item in organic:
        url = str(item.get("link", ""))
        if url.startswith(("http://", "https://")):
            found.append(
                {
                    "title": str(item.get("title", ""))[:200],
                    "url": url[:500],
                    "snippet": str(item.get("snippet", ""))[:400],
                }
            )
    return found


def parse(raw: str, results: int) -> list[FoundLead]:
    """The model's reply, checked: valid JSON, each lead pointing at a real result, one lead
    per result. Anything else is dropped."""
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1:
        return []
    try:
        data = json.loads(raw[start : end + 1])
    except ValueError:
        return []
    items = data.get("leads") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    leads: list[FoundLead] = []
    used: set[int] = set()
    for item in items:
        try:
            lead = FoundLead.model_validate(item)
        except ValidationError:
            continue
        if lead.n > results or lead.n in used or not lead.company.strip():
            continue
        used.add(lead.n)
        leads.append(lead)
    return leads


def _domain(value: str) -> str:
    """The company's domain as the model gave it, or "". The result's own host isn't used:
    it's usually a job board or a news site, not the company."""
    text = value.strip().lower().removeprefix("https://").removeprefix("http://")
    text = text.removeprefix("www.").split("/")[0]
    return text[:255] if "." in text and " " not in text else ""


def _posting(lead: FoundLead, item: dict[str, str], lane: WebLane) -> dict[str, Any]:
    details = [item["snippet"], f"Why: {lead.reason}" if lead.reason else ""]
    if lead.location:
        details.append(f"Open to: {lead.location}")
    if lead.rate:
        details.append(f"Rate: {lead.rate}")
    return {
        "company": lead.company.strip(),
        "title": (lead.role.strip() or lane.label)[:255],
        "url": item["url"],
        "description": "\n".join(d for d in details if d),
        "date_posted": "",  # the search's time window already applied the lane's age limit
        "company_domain": _domain(lead.company_domain),
        "tech_stack": [],
        "hiring_name": "",
        "source": SOURCE,
        "engagement": lane.engagement,
        "lane": lane.key,
    }


async def run_lane(db: Session, lane: WebLane, ctx: job_searcher.SearchContext) -> LaneResult:
    cfg = get_config().signals.web_search
    result = LaneResult(lane.key)
    items: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for query in lane.queries:
        result.searched += 1
        for item in await _search(query, lane, cfg.results_per_query):
            if item["url"] in seen_urls:
                continue
            seen_urls.add(item["url"])
            verdict = guard.screen(f"{item['title']}\n{item['snippet']}")
            if verdict.score >= guard._settings().block_score:
                result.screened_out += 1
                logger.warning("Lane %s dropped a result that read like instructions", lane.key)
                continue
            items.append(item)
    result.results = len(items)
    if not items:
        return result
    numbered = [
        {"n": i, **item, "host": (urlparse(item["url"]).hostname or "").removeprefix("www.")}
        for i, item in enumerate(items, start=1)
    ]
    prompt = prompts.render(
        "web_leads.j2",
        lane=lane,
        location_rule=cfg.location_rule,
        items=numbered,
        company=get_config().company,
    )
    raw = llm.complete(FEATURE, prompt, max_tokens=MAX_TOKENS, tier="fast")
    leads = parse(raw, len(items))[: cfg.max_leads_per_lane]
    result.proposed = len(leads)
    counts: dict[str, int] = {}
    for lead in leads:
        outcome = job_searcher.process_job(
            db, _posting(lead, items[lead.n - 1], lane), ctx, check_relevance=False
        )
        counts[outcome] = counts.get(outcome, 0) + 1
    result.counts = counts
    return result


def lanes_to_run(only: str | None = None) -> list[WebLane]:
    cfg = get_config().signals.web_search
    if not cfg.enabled:
        raise LaneError("Web search lanes are off. Turn them on with web_search.enabled.")
    if not credentials.get("SERPAPI_KEY"):
        raise LaneError("Web search lanes need a SerpApi key. Add it in Settings → Connections.")
    lanes = [lane for lane in cfg.lanes if only is None or lane.key == only]
    if not lanes:
        raise LaneError(f"No web search lane {only!r}" if only else "No web search lanes set up")
    return lanes


async def run(only: str | None = None) -> dict[str, Any]:
    """Every lane (or one), then the pipeline for each new lead. Needs a run scope; a lane
    that fails is logged and the others still run; a tripped cap stops the run."""
    lanes = lanes_to_run(only)
    signals = get_config().signals
    run_state = budget.current_run()
    db = app_db.SessionLocal()
    ctx = job_searcher.SearchContext(
        signals=signals,
        cutoff=datetime.now(timezone.utc) - timedelta(days=365),
        run_id=run_state.run_id,
    )
    summary: dict[str, Any] = {"lanes": [], "failed": []}
    try:
        for lane in lanes:
            try:
                lane_result = await run_lane(db, lane, ctx)
            except budget.BudgetExceeded:
                raise
            except ProviderError as exc:
                logger.warning("Web search lane %s failed: %s", lane.key, exc)
                summary["failed"].append({"lane": lane.key, "reason": str(exc)})
                continue
            summary["lanes"].append(lane_result.__dict__)
        for lead_id in ctx.new_lead_ids:
            lead = db.get(models.Lead, lead_id)
            if lead is not None:
                await pipeline.run_pipeline(db, lead)
    finally:
        summary["created"] = len(ctx.new_lead_ids)
        row = db.get(models.Run, run_state.run_id)
        if row is not None:  # shown with the run, and kept when the run is cut short
            row.summary = dict(summary)
            db.commit()
        db.close()
    logger.info("Web search lanes done: %s", summary)
    return summary


def status(db: Session) -> dict[str, Any]:
    """The lanes as configured, whether they can run, and the last run's summary."""
    from sqlalchemy import select

    cfg = get_config().signals.web_search
    last = db.execute(
        select(models.Run)
        .where(models.Run.name.in_(RUN_NAMES))
        .order_by(models.Run.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    return {
        "enabled": cfg.enabled,
        "configured": bool(credentials.get("SERPAPI_KEY")),
        "schedule": f"{cfg.day_of_week} {cfg.hour_utc:02d}:00 UTC",
        "lanes": [
            {"key": lane.key, "label": lane.label, "engagement": lane.engagement}
            for lane in cfg.lanes
        ],
        "last_run": None
        if last is None
        else {
            "id": last.id,
            "status": last.status,
            "created_at": last.created_at.isoformat(),
            "summary": last.summary or {},
        },
    }
