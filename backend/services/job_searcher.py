"""Search the job boards for postings that match the consultancy's signals (M12).

Everything the search looks for comes from signals.yaml: job titles, technologies, keywords,
regions, relevance, exclusions and the noise gate. Operator query overrides
(``search_query_overrides``) replace the configured job titles when present.

A source runs only when its env keys are set (``services.sources``). Every HTTP call goes through
``paid_api``, so ``MAX_SEARCH_CALLS_PER_RUN`` stops a run with status ``budget_exceeded``.

Calls per run: Adzuna makes one per query and region; SerpApi and JSearch one per region with the
queries OR-ed together; TheirStack one in total.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import db as app_db
import models
from consultancy.loader import get_config
from consultancy.schema import SearchRegion, Signals
from services import (
    budget,
    buying_signals,
    credentials,
    embedding_service,
    noise_gate,
    paid_api,
    pipeline,
    signal_detector,
)
from services.dedupe import lead_key, normalise_company
from services.job_scraper import _extract_domain, _extract_tech_stack
from services.signal_detector import keyword_hits
from services.sources import SOURCES, Source

logger = logging.getLogger(__name__)

ADZUNA_URL = "https://api.adzuna.com/v1/api/jobs/{country}/search/1"
THEIRSTACK_URL = "https://api.theirstack.com/v1/jobs/search"
SERPAPI_URL = "https://serpapi.com/search.json"
JSEARCH_URL = "https://jsearch.p.rapidapi.com/search"

NO_SOURCE_WARNING = "No job source is configured: set the keys for at least one source."


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ── Queries ───────────────────────────────────────────────────────────────────


def get_overrides(db: Session) -> list[str]:
    rows = db.execute(
        select(models.SearchQueryOverride).order_by(models.SearchQueryOverride.position)
    ).scalars()
    return [row.query for row in rows]


def get_queries(db: Session) -> list[str]:
    """Operator overrides when any exist, otherwise the configured job titles."""
    return get_overrides(db) or list(get_config().signals.job_titles)


def set_queries(db: Session, queries: list[str]) -> list[str]:
    """Replace the overrides. An empty list removes them, so config applies again."""
    db.query(models.SearchQueryOverride).delete()
    now = _now()
    for position, query in enumerate(queries):
        db.add(models.SearchQueryOverride(query=query, position=position, created_at=now))
    db.commit()
    return get_queries(db)


def _or_query(queries: list[str]) -> str:
    return " OR ".join(f'"{q}"' for q in queries)


# ── Fetchers (each returns normalised job dicts) ──────────────────────────────


def _job(**fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "company": "",
        "title": "",
        "url": "",
        "description": "",
        "date_posted": "",
        "company_domain": "",
        "tech_stack": [],
        "hiring_name": "",
        "source": "",
    }
    base.update({k: v or base[k] for k, v in fields.items()})
    return base


async def _fetch_adzuna(query: str, region: SearchRegion) -> list[dict[str, Any]]:
    search = get_config().signals.search
    params: dict[str, Any] = {
        "app_id": credentials.get("ADZUNA_APP_ID"),
        "app_key": credentials.get("ADZUNA_APP_KEY"),
        "what": query,
        "where": region.location,
        "results_per_page": search.results_per_query,
        "max_days_old": search.max_age_days,
        "sort_by": "date",
        "content-type": "application/json",
    }
    url = ADZUNA_URL.format(country=region.country.lower())
    async with paid_api.client("adzuna", paid_api.SEARCH, timeout=20) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
    return [
        _job(
            company=(j.get("company") or {}).get("display_name", ""),
            title=j.get("title", ""),
            url=j.get("redirect_url", ""),
            description=j.get("description", ""),
            date_posted=j.get("created", ""),
            source="adzuna",
        )
        for j in resp.json().get("results", [])
    ]


async def _fetch_serpapi(queries: list[str], region: SearchRegion) -> list[dict[str, Any]]:
    params: dict[str, Any] = {
        "engine": "google_jobs",
        "q": f"{_or_query(queries)} {region.location}",
        "gl": region.country.lower(),
        "api_key": credentials.get("SERPAPI_KEY"),
    }
    async with paid_api.client("serpapi", paid_api.SEARCH, timeout=25) as client:
        resp = await client.get(SERPAPI_URL, params=params)
        resp.raise_for_status()
    jobs = []
    for j in resp.json().get("jobs_results", []):
        options = j.get("apply_options") or [{}]
        jobs.append(
            _job(
                company=j.get("company_name", ""),
                title=j.get("title", ""),
                url=options[0].get("link", ""),
                description=j.get("description", ""),
                source="serpapi",
            )
        )
    return jobs


async def _fetch_jsearch(queries: list[str], region: SearchRegion) -> list[dict[str, Any]]:
    search = get_config().signals.search
    headers = {
        "X-RapidAPI-Key": credentials.get("RAPIDAPI_KEY"),
        "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
    }
    params: dict[str, Any] = {
        "query": f"{_or_query(queries)} in {region.location}",
        "country": region.country.lower(),
        "date_posted": "week" if search.max_age_days <= 7 else "month",
        "num_pages": "1",
    }
    async with paid_api.client("jsearch", paid_api.SEARCH, timeout=25) as client:
        resp = await client.get(JSEARCH_URL, headers=headers, params=params)
        resp.raise_for_status()
    return [
        _job(
            company=j.get("employer_name", ""),
            title=j.get("job_title", ""),
            url=j.get("job_apply_link", ""),
            description=j.get("job_description", ""),
            date_posted=j.get("job_posted_at_datetime_utc", ""),
            company_domain=j.get("employer_website", ""),
            source="jsearch",
        )
        for j in resp.json().get("data", [])
    ]


def _slug(technology: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", technology.lower()).strip("-")


async def _fetch_theirstack(queries: list[str], signals: Signals) -> list[dict[str, Any]]:
    payload: dict[str, Any] = {
        "job_title_or": queries,
        "job_country_code_or": sorted({r.country for r in signals.search.regions}),
        "posted_at_max_age_days": signals.search.max_age_days,
        "limit": signals.search.results_per_query,
        "page": 0,
    }
    if signals.technologies:
        payload["job_technology_slug_or"] = [_slug(t) for t in signals.technologies]
    if signals.keywords:
        payload["job_description_contains_or"] = list(signals.keywords)
    headers = {
        "Authorization": f"Bearer {credentials.get('THEIRSTACK_KEY')}",
        "Content-Type": "application/json",
    }
    async with paid_api.client("theirstack", paid_api.SEARCH, timeout=30) as client:
        resp = await client.post(THEIRSTACK_URL, json=payload, headers=headers)
        resp.raise_for_status()
    jobs = []
    for j in resp.json().get("data", []):
        hiring = (j.get("hiring_team") or [{}])[0]
        jobs.append(
            _job(
                company=j.get("company", ""),
                title=j.get("job_title", ""),
                url=j.get("url") or j.get("source_url", ""),
                description=j.get("description", ""),
                date_posted=j.get("date_posted", ""),
                company_domain=j.get("company_domain", ""),
                hiring_name=hiring.get("full_name", ""),
                source="theirstack",
            )
        )
    return jobs


# The only job sources Pitchwire supports. Keys match services.sources.SOURCES.
SOURCE_FETCHERS = {
    "adzuna": _fetch_adzuna,
    "theirstack": _fetch_theirstack,
    "serpapi": _fetch_serpapi,
    "jsearch": _fetch_jsearch,
}


async def _fetch_batches(
    source: Source, queries: list[str], signals: Signals
) -> AsyncIterator[list[dict[str, Any]]]:
    """Yield each call's results as soon as it returns, so a run stopped by a cap still keeps
    what it already fetched."""
    if source.key == "adzuna":
        for region in signals.search.regions:
            for query in queries:
                yield await _fetch_adzuna(query, region)
    elif source.key == "theirstack":
        yield await _fetch_theirstack(queries, signals)
    else:
        fetch = _fetch_serpapi if source.key == "serpapi" else _fetch_jsearch
        for region in signals.search.regions:
            yield await fetch(queries, region)


# ── Filters ───────────────────────────────────────────────────────────────────


def _words(text: str) -> set[str]:
    return set(re.sub(r"[^a-z0-9+#]+", " ", text.lower()).split())


def is_relevant(title: str, description: str, signals: Signals | None = None) -> bool:
    """Whether a posting is on-niche.

    By default: a configured job title in the title (every word of it, any order), OR at least
    ``relevance.min_description_matches`` configured keywords in the title+description.

    With ``relevance.require_title_and_keywords`` on: a title match is required AND it must be
    backed by at least ``min_description_matches`` keywords, so a matching role at an off-niche
    employer (no ICP signal in the text) is dropped instead of kept on the title alone.
    """
    signals = signals or get_config().signals
    title_words = _words(title)
    title_match = any(_words(t) <= title_words for t in signals.job_titles)
    needed = signals.relevance.min_description_matches
    text = f"{title} {description}".lower()
    keyword_matches = sum(1 for keyword in signals.keywords if keyword_hits(text, keyword))

    if signals.relevance.require_title_and_keywords:
        return title_match and (needed == 0 or keyword_matches >= needed)
    if title_match or needed == 0:
        return True
    return keyword_matches >= needed


def _is_stale(date_posted: str, cutoff: datetime) -> bool:
    if not date_posted:
        return False
    try:
        posted = datetime.fromisoformat(date_posted.replace("Z", "+00:00"))
    except ValueError:
        return False
    if posted.tzinfo is None:
        posted = posted.replace(tzinfo=timezone.utc)
    return posted < cutoff


# ── Processing ────────────────────────────────────────────────────────────────


@dataclass
class SearchContext:
    signals: Signals
    cutoff: datetime
    run_id: int | None
    seen_keys: set[str] = field(default_factory=set)
    seen_postings: set[tuple[str, str]] = field(default_factory=set)  # (company, title), M59
    counts: Counter[str] = field(default_factory=Counter)
    new_lead_ids: list[int] = field(default_factory=list)


def log_gated(
    db: Session,
    job: dict[str, Any],
    decision: noise_gate.GateDecision,
    run_id: int | None,
) -> None:
    db.add(
        models.NoiseGateLog(
            run_id=run_id,
            source=job["source"] or "manual",
            company_name=job["company"][:255],
            job_title=job["title"][:255],
            job_url=(job["url"] or None) and job["url"][:512],
            reason_code=decision.code,
            reason=decision.reason,
            created_at=_now(),
        )
    )
    db.commit()


def _exists(db: Session, key: str | None) -> bool:
    if key is None:
        return False
    return (
        db.execute(select(models.Lead.id).where(models.Lead.dedupe_key == key)).first() is not None
    )


SAME_POSTING_DAYS = 30  # a job posted again under another link within this window is a repeat


def _title_key(title: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", title.lower()).split())


def _posting_key(company: str, title: str) -> tuple[str, str]:
    return normalise_company(company), _title_key(title)


def _posted_recently(db: Session, company: str, title: str) -> bool:
    """A lead for the same company and job title made in the last SAME_POSTING_DAYS (M59).

    Job boards list one job under several links (one per city, or reposted), which the
    link-based key can't see. Any status counts, so a rejected job doesn't come back."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=SAME_POSTING_DAYS)).replace(tzinfo=None)
    wanted = _posting_key(company, title)
    rows = db.execute(
        select(models.Lead.company_name, models.Lead.job_title).where(
            models.Lead.created_at >= cutoff,
            func.lower(models.Lead.job_title) == title.lower(),
        )
    ).all()
    return any(_posting_key(c, t) == wanted for c, t in rows)


def process_job(
    db: Session, job: dict[str, Any], ctx: SearchContext, check_relevance: bool = True
) -> str:
    """Filter, gate and save one posting. Returns the outcome counted in the run summary.

    ``check_relevance=False`` skips the job-title and keyword filter, for web search lanes
    (M60), whose queries and model already chose the result for the lane."""
    company, title = job["company"].strip(), job["title"].strip()
    if not company or not title:
        return "empty"
    description = job["description"] or ""
    if check_relevance and not is_relevant(title, description, ctx.signals):
        return "irrelevant"
    if _is_stale(job["date_posted"], ctx.cutoff):
        return "stale"

    key = lead_key(company, job["url"])
    if key is not None and (key in ctx.seen_keys or _exists(db, key)):
        return "duplicate"
    posting_key = _posting_key(company, title)
    if posting_key in ctx.seen_postings or _posted_recently(db, company, title):
        return "duplicate"
    if key is not None:
        ctx.seen_keys.add(key)
    ctx.seen_postings.add(posting_key)

    posting = noise_gate.Posting(
        company=company,
        title=title,
        description=description,
        url=job["url"],
        domain=job["company_domain"],
    )
    decision = noise_gate.run(db, posting, ctx.signals)
    if decision.gated:
        log_gated(db, job, decision, ctx.run_id)
        return "excluded" if decision.code in ("excluded_company", "competitor") else "gated"

    lead = models.Lead(
        company_name=company[:255],
        job_title=title[:255],
        job_url=job["url"][:512] or None,
        source=job["source"],
        raw_jd=description,
        tech_stack=job["tech_stack"] or _extract_tech_stack(description),
        signal_category=signal_detector.classify(f"{title} {description}", ctx.signals),
        company_domain=job["company_domain"] or _extract_domain(company),
        dedupe_key=key,
        status="DRAFT",
        engagement=job.get("engagement"),
        lane=job.get("lane"),
    )
    if job["hiring_name"]:
        lead.contact_name = job["hiring_name"]
    # Embed before writing: the usage row is written in its own session (SQLite single writer).
    if description and embedding_service.enabled():
        try:
            lead.jd_embedding = embedding_service.embed(description, "lead_embedding")
        except budget.BudgetExceeded:
            raise
        except Exception:
            logger.exception("Embedding failed for %r", company)
    db.add(lead)
    db.commit()
    pipeline.init_stages(db, lead, done=("search", "noise_gate"))
    buying_signals.record_job_posting(db, lead)
    ctx.new_lead_ids.append(lead.id)
    logger.info("[%s] Created lead %s: %s", job["source"], lead.id, company)
    return "created"


# ── Main cycle ────────────────────────────────────────────────────────────────


COUNT_NAMES = (
    "fetched",
    "created",
    "duplicate",
    "irrelevant",
    "stale",
    "gated",
    "excluded",
    "empty",
    "source_errors",
)


def _save_summary(db: Session, run_id: int, summary: dict[str, Any], ctx: SearchContext) -> None:
    summary["counts"] = {name: ctx.counts.get(name, 0) for name in COUNT_NAMES}
    row = db.get(models.Run, run_id)
    if row is not None:
        row.summary = dict(summary)
        db.commit()


async def run_search_cycle(keywords: str | None = None) -> dict[str, Any]:
    """One search run across every configured source, then the pipeline for each new lead.

    Must run inside a budget run scope. ``keywords`` replaces the queries for this run only.
    Counts are saved after every batch, so a run killed partway keeps what it counted.
    """
    signals = get_config().signals
    run = budget.current_run()
    db = app_db.SessionLocal()
    ctx = SearchContext(
        signals=signals,
        cutoff=_now() - timedelta(days=signals.search.max_age_days),
        run_id=run.run_id,
    )
    summary: dict[str, Any] = {"sources_run": [], "sources_skipped": [], "warnings": []}
    try:
        queries = [keywords.strip()] if keywords and keywords.strip() else get_queries(db)
        for source in SOURCES:
            if not source.configured():
                logger.info("Job source %s skipped: missing keys", source.key)
                summary["sources_skipped"].append(source.key)
                continue
            summary["sources_run"].append(source.key)
            try:
                async for jobs in _fetch_batches(source, queries, signals):
                    ctx.counts["fetched"] += len(jobs)
                    for job in jobs:
                        ctx.counts[process_job(db, job, ctx)] += 1
                    _save_summary(db, run.run_id, summary, ctx)
            except budget.BudgetExceeded:
                raise
            except Exception as exc:  # one failing source must not stop the others
                logger.warning("Job source %s failed: %s", source.key, exc)
                ctx.counts["source_errors"] += 1
        if not summary["sources_run"]:
            logger.warning(NO_SOURCE_WARNING)
            summary["warnings"].append(NO_SOURCE_WARNING)

        for lead_id in ctx.new_lead_ids:
            lead = db.get(models.Lead, lead_id)
            if lead is not None:
                await pipeline.run_pipeline(db, lead)
    finally:
        _save_summary(db, run.run_id, summary, ctx)
        db.close()

    logger.info("Search run %s done: %s", run.run_id, summary["counts"])
    return {"run_id": run.run_id, **summary}


def mark_interrupted_runs(db: Session) -> int:
    """At startup, a search run still queued or running died with the server: say so."""
    rows = (
        db.execute(
            select(models.Run).where(
                models.Run.name.in_(INTERRUPTIBLE_RUN_NAMES),
                models.Run.status.in_(("queued", "running")),
            )
        )
        .scalars()
        .all()
    )
    for row in rows:
        row.status = "interrupted"
        row.finished_at = row.finished_at or _now()
    db.commit()
    if rows:
        logger.warning("Marked %d search run(s) interrupted: %s", len(rows), [r.id for r in rows])
    return len(rows)


# ── Status ────────────────────────────────────────────────────────────────────


SEARCH_RUN_NAMES = ("api:scraper_run", "cron:job_search", "cron:startup_search")
# Background runs that a restart can leave "running": searches and CSV imports (M20).
INTERRUPTIBLE_RUN_NAMES = (
    *SEARCH_RUN_NAMES,
    "api:leads_import",
    "api:web_leads_run",
    "cron:web_leads",
)


def get_status(db: Session) -> dict[str, Any]:
    last = db.execute(
        select(models.Run)
        .where(models.Run.name.in_(SEARCH_RUN_NAMES))
        .order_by(models.Run.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    return {
        "last_run": (
            {"run_id": last.id, "status": last.status, "created_at": last.created_at.isoformat()}
            if last
            else None
        ),
        "queries": get_queries(db),
        "queries_from": "override" if get_overrides(db) else "config",
        "sources": [
            {
                "key": s.key,
                "label": s.label,
                "status": "configured" if s.configured() else "missing_keys",
            }
            for s in SOURCES
        ],
    }
