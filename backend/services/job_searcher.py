"""
Autonomous job searcher — polls 4 sources for Canadian Microsoft-stack job
postings and creates new leads in the database automatically.

Sources:
  1. Adzuna Canada       — ADZUNA_APP_ID + ADZUNA_APP_KEY
  2. TheirStack          — THEIRSTACK_API_KEY
  3. SerpApi Google Jobs — SERPAPI_KEY
  4. JSearch (RapidAPI)  — JSEARCH_RAPIDAPI_KEY
"""

import asyncio
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from sqlalchemy.orm import Session

load_dotenv()

import models
from db import SessionLocal
from services import ai_readiness_scorer, budget, embedding_service, paid_api
from services.job_scraper import _extract_domain, _extract_tech_stack
from services.noise_gate import run as noise_gate_run
from services.signal_detector import classify_signal

logger = logging.getLogger(__name__)

# ── URLs ──────────────────────────────────────────────────────────────────────
ADZUNA_URL = "https://api.adzuna.com/v1/api/jobs/ca/search/1"
THEIRSTACK_URL = "https://api.theirstack.com/v1/jobs/search"
SERPAPI_URL = "https://serpapi.com/search.json"
JSEARCH_URL = "https://jsearch.p.rapidapi.com/search"
CAREERJET_URL = "http://public.api.careerjet.net/search"

# TheirStack job-title patterns (Microsoft data roles)
THEIRSTACK_TITLE_PATTERNS = [
    "power bi",
    "azure data",
    "microsoft fabric",
    "power platform",
    "azure synapse",
    "business intelligence",
    "data engineer azure",
    "azure analytics",
]

# Queries used for Adzuna + SerpApi + JSearch (loaded dynamically from file)
_QUERIES_FILE = Path(__file__).parent.parent / "search_queries.json"
_DEFAULT_QUERIES = [
    "Power BI developer",
    "Azure Data Engineer",
    "Microsoft Fabric",
    "Power Platform developer",
    "Azure Synapse",
    "Business Intelligence developer",
    "Data Analytics Microsoft",
    "Azure cloud data",
]

MAX_AGE_DAYS = 7
RESULTS_PER_QUERY = 10

# ── Relevance filter ──────────────────────────────────────────────────────────
# Job title must contain at least one of these to pass
_RELEVANT_TITLE_TERMS = [
    "power bi",
    "azure",
    "data engineer",
    "data analyst",
    "bi developer",
    "business intelligence",
    "microsoft fabric",
    "synapse",
    "databricks",
    "data architect",
    "analytics engineer",
    "etl",
    "data warehouse",
    "data warehousing",
    "power platform",
    "data platform",
    "machine learning engineer",
    "data science",
    "data modell",
    "sql developer",
    "reporting analyst",
    "analytics developer",
]

# If title doesn't match, description must contain 2+ of these Microsoft-specific terms
_RELEVANT_DESC_TERMS = [
    "power bi",
    "azure data",
    "azure synapse",
    "azure databricks",
    "microsoft fabric",
    "data factory",
    "adf",
    "power platform",
    "azure sql",
    "azure storage",
    "azure analytics",
    "azure machine learning",
    "fabric capacity",
    "onelake",
    "delta lake",
    "medallion",
]


def _is_relevant(title: str, description: str) -> bool:
    """Return True if the job is a Microsoft data/analytics role."""
    tl = title.lower()
    if any(kw in tl for kw in _RELEVANT_TITLE_TERMS):
        return True
    dl = description.lower()
    return sum(1 for kw in _RELEVANT_DESC_TERMS if kw in dl) >= 2


def _load_queries() -> list[str]:
    if _QUERIES_FILE.exists():
        try:
            return json.loads(_QUERIES_FILE.read_text())
        except Exception:
            pass
    return _DEFAULT_QUERIES.copy()


def get_queries() -> list[str]:
    return _load_queries()


def set_queries(queries: list[str]) -> list[str]:
    _QUERIES_FILE.write_text(json.dumps(queries, indent=2))
    return queries


last_run: Optional[datetime] = None
leads_found_total: int = 0


# ── Fetchers ──────────────────────────────────────────────────────────────────


async def _fetch_adzuna(
    query: str, location: str = "Canada", country: str = "ca", job_type: str = "any"
) -> list[dict]:
    """Adzuna — returns normalised job dicts."""
    app_id = os.environ.get("ADZUNA_APP_ID", "")
    app_key = os.environ.get("ADZUNA_APP_KEY", "")
    if not app_id or not app_key:
        logger.warning("Adzuna keys not set — skipping")
        return []
    url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/1"
    what = f"{query} remote" if job_type == "remote" else query
    params: dict[str, Any] = {
        "app_id": app_id,
        "app_key": app_key,
        "what": what,
        "where": location,
        "results_per_page": RESULTS_PER_QUERY,
        "sort_by": "date",
        "content-type": "application/json",
    }
    if job_type == "full_time":
        params["full_time"] = 1
    elif job_type == "contract":
        params["contract"] = 1
    async with paid_api.client("adzuna", "job_search", timeout=20) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
    raw = resp.json().get("results", [])
    return [
        {
            "company": j.get("company", {}).get("display_name", ""),
            "title": j.get("title", ""),
            "url": j.get("redirect_url", ""),
            "description": j.get("description", ""),
            "date_posted": j.get("created", ""),
            "company_domain": "",
            "tech_stack": [],
            "hiring_name": "",
            "source": "adzuna",
        }
        for j in raw
    ]


async def _fetch_theirstack() -> list[dict]:
    """TheirStack — LinkedIn-derived, includes hiring team hints."""
    api_key = os.environ.get("THEIRSTACK_API_KEY", "")
    if not api_key:
        logger.warning("THEIRSTACK_API_KEY not set — skipping")
        return []

    slug_map = {
        "power-bi": "Power BI",
        "microsoft-power-bi": "Power BI",
        "microsoft-fabric": "Microsoft Fabric",
        "azure-data-factory": "Azure Data Factory",
        "azure-synapse": "Azure Synapse",
        "azure-synapse-analytics": "Azure Synapse",
        "azure-databricks": "Azure Databricks",
        "databricks": "Databricks",
        "microsoft-azure": "Azure",
        "azure-sql": "Azure SQL",
        "azure-storage": "Azure Storage",
        "delta-lake": "Delta Lake",
        "microsoft-power-platform": "Power Platform",
        "power-apps": "Power Apps",
        "power-automate": "Power Automate",
        "microsoft-purview": "Microsoft Purview",
    }
    payload = {
        "job_title_pattern_or": THEIRSTACK_TITLE_PATTERNS,
        "job_country_code_or": ["CA"],
        "posted_at_max_age_days": MAX_AGE_DAYS,
        "limit": 50,
        "page": 0,
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    async with paid_api.client("theirstack", "job_search", timeout=30) as client:
        resp = await client.post(THEIRSTACK_URL, json=payload, headers=headers)
        resp.raise_for_status()
    results: list[dict[str, Any]] = []
    for j in resp.json().get("data", []):
        hiring = (j.get("hiring_team") or [{}])[0]
        tech = list({slug_map[s] for s in (j.get("technology_slugs") or []) if s in slug_map})
        results.append(
            {
                "company": j.get("company", ""),
                "title": j.get("job_title", ""),
                "url": j.get("url") or j.get("source_url", ""),
                "description": j.get("description", ""),
                "date_posted": j.get("date_posted", ""),
                "company_domain": j.get("company_domain", ""),
                "tech_stack": tech,
                "hiring_name": hiring.get("full_name", ""),
                "source": "theirstack",
            }
        )
    return results


async def _fetch_serpapi(
    query: str, location: str = "Canada", country: str = "ca", job_type: str = "any"
) -> list[dict]:
    """SerpApi Google Jobs — aggregates thousands of job boards."""
    api_key = os.environ.get("SERPAPI_KEY", "")
    if not api_key:
        return []
    q = f"{query} {location}"
    if job_type == "remote":
        q += " remote"
    elif job_type == "contract":
        q += " contract"
    params: dict[str, Any] = {
        "engine": "google_jobs",
        "q": q,
        "gl": country,
        "chips": "date_posted:week",
        "api_key": api_key,
        "num": 10,
    }
    async with paid_api.client("serpapi", "job_search", timeout=25) as client:
        resp = await client.get(SERPAPI_URL, params=params)
        resp.raise_for_status()
    results: list[dict[str, Any]] = []
    for j in resp.json().get("jobs_results", []):
        apply_link = ""
        opts = j.get("apply_options") or []
        if opts:
            apply_link = opts[0].get("link", "")
        results.append(
            {
                "company": j.get("company_name", ""),
                "title": j.get("title", ""),
                "url": apply_link,
                "description": j.get("description", ""),
                "date_posted": "",
                "company_domain": "",
                "tech_stack": [],
                "hiring_name": "",
                "source": "serpapi",
            }
        )
    return results


async def _fetch_jsearch(
    query: str, location: str = "Canada", country: str = "ca", job_type: str = "any"
) -> list[dict]:
    """JSearch (RapidAPI) — LinkedIn + Indeed + Glassdoor aggregator."""
    api_key = os.environ.get("JSEARCH_RAPIDAPI_KEY", "")
    if not api_key:
        return []
    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
    }
    q = f"{query} {location}"
    if job_type == "remote":
        q += " remote"
    elif job_type == "contract":
        q += " contract"
    params: dict[str, Any] = {
        "query": q,
        "date_posted": "week",
        "num_pages": "1",
    }
    async with paid_api.client("jsearch", "job_search", timeout=25) as client:
        resp = await client.get(JSEARCH_URL, headers=headers, params=params)
        resp.raise_for_status()
    results: list[dict[str, Any]] = []
    for j in resp.json().get("data", []):
        results.append(
            {
                "company": j.get("employer_name", ""),
                "title": j.get("job_title", ""),
                "url": j.get("job_apply_link", ""),
                "description": j.get("job_description", ""),
                "date_posted": j.get("job_posted_at_datetime_utc", ""),
                "company_domain": j.get("employer_website", ""),
                "tech_stack": [],
                "hiring_name": "",
                "source": "jsearch",
            }
        )
    return results


async def _fetch_jooble(query: str) -> list[dict]:
    """Jooble Canada — HTML scraper (no API key required)."""
    import urllib.parse

    params = urllib.parse.urlencode({"rgn": "canada", "ukw": query})
    url = f"https://jooble.org/SearchJobForm.aspx?{params}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "en-CA,en-US;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Referer": "https://jooble.org/",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "same-origin",
        "Upgrade-Insecure-Requests": "1",
    }
    try:
        async with paid_api.client(
            "jooble", "job_search", timeout=25, headers=headers, follow_redirects=True
        ) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                logger.warning(f"Jooble blocked: {resp.status_code} for '{query}'")
                return []
    except budget.BudgetExceeded:
        raise
    except Exception as e:
        logger.warning(f"Jooble fetch error: {e}")
        return []

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(resp.text, "html.parser")

    results: list[dict[str, Any]] = []
    for li in soup.select("li[class*='vacancy'], article[class*='vacancy'], li[id*='vacancy']"):
        title_el = li.select_one("h2, h3, [class*='title'], [class*='position']")
        company_el = li.select_one("[class*='company'], [class*='employer']")
        desc_el = li.select_one("[class*='description'], [class*='snippet'], p")
        link_el = li.select_one("a[href]")

        title = title_el.get_text(strip=True) if title_el else ""
        company = company_el.get_text(strip=True) if company_el else ""
        desc = desc_el.get_text(strip=True) if desc_el else ""

        href = link_el["href"] if link_el else ""
        if href and not href.startswith("http"):
            href = f"https://ca.jooble.org{href}"

        if not title:
            continue

        results.append(
            {
                "company": company,
                "title": title,
                "url": href,
                "description": desc,
                "date_posted": "",
                "company_domain": "",
                "tech_stack": [],
                "hiring_name": "",
                "source": "jooble",
            }
        )

    logger.info(f"Jooble scraped {len(results)} jobs for '{query}'")
    return results


async def _fetch_indeed(
    query: str, location: str = "Canada", country: str = "ca", job_type: str = "any"
) -> list[dict]:
    """Indeed Job Search (RapidAPI — indeed12)."""
    api_key = os.environ.get("INDEED_RAPIDAPI_KEY", "")
    if not api_key:
        return []
    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": "indeed12.p.rapidapi.com",
    }
    q = f"{query} remote" if job_type == "remote" else query
    params: dict[str, Any] = {
        "query": q,
        "location": location,
        "locality": country,
        "start": "1",
    }
    try:
        async with paid_api.client("indeed", "job_search", timeout=25) as client:
            resp = await client.get(
                "https://indeed12.p.rapidapi.com/jobs/search",
                headers=headers,
                params=params,
            )
        if resp.status_code != 200:
            logger.warning(f"Indeed {resp.status_code} for '{query}': {resp.text[:150]}")
            return []

        data = resp.json()
        jobs = data.get("hits", data.get("data", data.get("jobs", [])))
    except budget.BudgetExceeded:
        raise
    except Exception as e:
        logger.warning(f"Indeed exception for '{query}': {type(e).__name__}: {e}")
        return []
    results: list[dict[str, Any]] = []
    for j in jobs:
        link = j.get("link", "")
        if link and not link.startswith("http"):
            link = f"https://ca.indeed.com{link}"
        ts = j.get("pub_date_ts_milli")
        date_str = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).isoformat() if ts else ""
        results.append(
            {
                "company": j.get("company_name", "") or j.get("company", ""),
                "title": j.get("title", ""),
                "url": link,
                "description": j.get("description", "") or j.get("snippet", ""),
                "date_posted": date_str,
                "company_domain": "",
                "tech_stack": [],
                "hiring_name": "",
                "source": "indeed",
            }
        )
    return results


async def _fetch_careerjet(
    query: str, location: str = "Canada", country: str = "ca", job_type: str = "any"
) -> list[dict]:
    """Careerjet — free API, no key required beyond affiliate ID."""
    affid = os.environ.get("CAREERJET_AFFID", "")
    if not affid:
        return []
    _locale_map = {"ca": "en_CA", "us": "en_US", "gb": "en_GB", "au": "en_AU"}
    kw = f"{query} remote" if job_type == "remote" else query
    params: dict[str, Any] = {
        "keywords": kw,
        "location": location,
        "affid": affid,
        "locale_code": _locale_map.get(country, "en_CA"),
        "pagesize": RESULTS_PER_QUERY,
        "page": 1,
        "user_ip": "1.1.1.1",
        "url": "http://signalhunter.app",
        "user_agent": "SignalHunter/1.0",
    }
    async with paid_api.client("careerjet", "job_search", timeout=20) as client:
        resp = await client.get(CAREERJET_URL, params=params)
        resp.raise_for_status()
    return [
        {
            "company": j.get("company", ""),
            "title": j.get("title", ""),
            "url": j.get("url", ""),
            "description": j.get("description", ""),
            "date_posted": j.get("date", ""),
            "company_domain": "",
            "tech_stack": [],
            "hiring_name": "",
            "source": "careerjet",
        }
        for j in resp.json().get("jobs", [])
    ]


# ── Save ──────────────────────────────────────────────────────────────────────


async def _process_and_save(
    db: Session,
    job: dict,
    seen_this_cycle: set,
    cutoff: datetime,
) -> tuple[bool, str, int | None]:
    """Deduplicate, noise-gate, and persist one normalised job dict."""
    company = job["company"].strip()
    title = job["title"].strip()
    job_url = job["url"].strip()
    summary = job["description"]
    source = job["source"]

    if not company or not title:
        return False, "empty", None

    # Relevance filter — must be a Microsoft data/analytics role
    if not _is_relevant(title, summary):
        logger.debug(f"[{source}] Skipped irrelevant: '{title}' at '{company}'")
        return False, "irrelevant", None

    # Age filter
    if job["date_posted"]:
        try:
            raw = job["date_posted"].replace("Z", "+00:00")
            pub_dt = datetime.fromisoformat(raw)
            if pub_dt.tzinfo is None:
                pub_dt = pub_dt.replace(tzinfo=timezone.utc)
            if pub_dt < cutoff:
                return False, "stale", None
        except ValueError:
            pass

    # Within-cycle dedup
    cycle_key = (company.lower(), title.lower()[:60])
    if cycle_key in seen_this_cycle:
        return False, "duplicate_cycle", None
    seen_this_cycle.add(cycle_key)

    # DB dedup
    exists = (
        job_url and db.query(models.Lead).filter(models.Lead.job_url == job_url).first()
    ) or db.query(models.Lead).filter(
        models.Lead.company_name == company,
        models.Lead.job_title == title,
    ).first()
    if exists:
        return False, "duplicate_db", None

    # Noise gate
    gate = noise_gate_run(company, summary)
    if gate["is_recruiter"]:
        logger.debug(f"[{source}] Blocked '{company}': {gate['reason']}")
        return False, "noise_gate", None

    tech_stack = job["tech_stack"] or _extract_tech_stack(summary)
    signal = classify_signal(title + " " + summary)
    ai_score = ai_readiness_scorer.score_from_jd(summary)[1]
    domain = job["company_domain"] or _extract_domain(company)

    lead = models.Lead(
        company_name=company,
        job_title=title,
        job_url=job_url,
        source=source,
        raw_jd=summary,
        tech_stack=tech_stack,
        signal_category=signal,
        ai_readiness_score=ai_score,
        company_domain=domain,
        status="DRAFT",
    )
    if job["hiring_name"]:
        lead.contact_name = job["hiring_name"]

    db.add(lead)
    db.flush()

    try:
        lead.jd_embedding = embedding_service.embed(summary, "lead_embedding")
    except budget.BudgetExceeded:
        raise
    except Exception:
        pass

    db.commit()
    logger.info(f"[{source}] Created: {company} — {title}")
    return True, "", lead.id


# ── Contact auto-enrichment ───────────────────────────────────────────────────


async def _auto_enrich_new_leads(lead_ids: list[int]) -> None:
    """
    Background task: find a LinkedIn contact for each newly created lead.
    Runs DuckDuckGo search (keyless) → SerpAPI → Apollo → Hunter cascade.
    Rate-limited to one request every 3 seconds to avoid blocks.
    Capped at 8 leads per cycle.
    """
    from services import contact_finder

    db: Session = SessionLocal()
    try:
        with budget.run_scope("task:auto_enrich"):
            await _enrich_leads(db, contact_finder, lead_ids)
    except budget.BudgetExceeded:
        logger.error("Auto-enrichment stopped: budget cap reached")
    finally:
        db.close()


async def _enrich_leads(db: Session, contact_finder: Any, lead_ids: list[int]) -> None:
    for lead_id in lead_ids[:8]:
        lead = db.get(models.Lead, lead_id)
        if not lead:
            continue
        if db.query(models.ContactIntel).filter(models.ContactIntel.lead_id == lead_id).first():
            continue
        # Skip if already found via TheirStack hiring_name (has contact_name but no email)
        # We still want to enrich those for a LinkedIn URL at minimum.

        try:
            data = await contact_finder.enrich(lead.company_domain or "", lead.company_name or "")
            if data:
                row = models.ContactIntel(
                    lead_id=lead_id,
                    enriched_at=datetime.utcnow(),
                    **data,
                )
                db.add(row)
                lead.contact_name = (
                    f"{data.get('first_name', '')} {data.get('last_name', '')}".strip()
                    or lead.contact_name
                )
                lead.contact_email = data.get("email") or lead.contact_email
                lead.contact_title = data.get("title") or lead.contact_title
                lead.updated_at = datetime.utcnow()
                db.commit()
                logger.info(f"Auto-enriched lead {lead_id}: {lead.contact_name}")
        except budget.BudgetExceeded:
            logger.error("Auto-enrichment stopped: budget cap reached")
            db.rollback()
            break
        except Exception as e:
            logger.warning(f"Auto-enrichment failed for lead {lead_id}: {e}")
            db.rollback()

        await asyncio.sleep(3)


# ── Main cycle ────────────────────────────────────────────────────────────────


async def run_search_cycle(
    location: str = "Canada",
    country: str = "ca",
    job_type: str = "any",
    keywords: str | None = None,
) -> dict:
    """Run one full search cycle across all sources concurrently."""
    global last_run, leads_found_total

    db: Session = SessionLocal()
    created = 0
    skipped = 0
    irrelevant = 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)
    seen_this_cycle: set[tuple[str, str]] = set()

    queries = [keywords] if keywords else _load_queries()

    try:
        all_jobs: list[dict] = []

        for query in queries:
            results = await asyncio.gather(
                _fetch_adzuna(query, location, country, job_type),
                _fetch_serpapi(query, location, country, job_type),
                _fetch_indeed(query, location, country, job_type),
                _fetch_careerjet(query, location, country, job_type),
                return_exceptions=True,
            )
            for source_name, res in zip(["adzuna", "serpapi", "indeed", "careerjet"], results):
                if isinstance(res, budget.BudgetExceeded):
                    raise res
                if isinstance(res, BaseException):
                    logger.warning(f"{source_name} query '{query}' failed: {res}")
                else:
                    all_jobs.extend(res)

        for query in queries[:4]:
            try:
                js_res = await _fetch_jsearch(query, location, country, job_type)
                all_jobs.extend(js_res)
                await asyncio.sleep(3)
            except budget.BudgetExceeded:
                raise
            except Exception as e:
                logger.warning(f"jsearch query '{query}' failed: {e}")
                if "429" in str(e):
                    logger.info("JSearch rate limit hit — skipping remaining queries")
                    break

        # ── 2: TheirStack ─────────────────────────────────────────────────────
        try:
            ts_results = await _fetch_theirstack()
        except budget.BudgetExceeded:
            raise
        except Exception as e:
            logger.warning(f"TheirStack failed: {e}")
            ts_results = []

        new_lead_ids: list[int] = []

        # Process all per-query results
        for job in all_jobs:
            ok, reason, lead_id = await _process_and_save(db, job, seen_this_cycle, cutoff)
            if ok:
                created += 1
                if lead_id:
                    new_lead_ids.append(lead_id)
            elif reason == "irrelevant":
                irrelevant += 1
            else:
                skipped += 1

        # Process TheirStack results
        logger.info(f"TheirStack returned {len(ts_results)} jobs")
        for job in ts_results:
            ok, reason, lead_id = await _process_and_save(db, job, seen_this_cycle, cutoff)
            if ok:
                created += 1
                if lead_id:
                    new_lead_ids.append(lead_id)
            elif reason == "irrelevant":
                irrelevant += 1
            else:
                skipped += 1

    finally:
        db.close()

    logger.info(f"Cycle done — created={created}, irrelevant={irrelevant}, skipped={skipped}")
    last_run = datetime.utcnow()
    leads_found_total += created

    if new_lead_ids:
        logger.info(
            f"Launching background contact enrichment for {min(len(new_lead_ids), 8)} new leads…"
        )
        asyncio.create_task(_auto_enrich_new_leads(new_lead_ids))

    return {
        "created": created,
        "irrelevant": irrelevant,
        "skipped": skipped,
        "last_run": last_run.isoformat(),
    }


def get_status() -> dict:
    active = ["adzuna"]
    if os.environ.get("THEIRSTACK_API_KEY"):
        active.append("theirstack")
    if os.environ.get("SERPAPI_KEY"):
        active.append("serpapi")
    if os.environ.get("JSEARCH_RAPIDAPI_KEY"):
        active.append("jsearch")
    if os.environ.get("INDEED_RAPIDAPI_KEY"):
        active.append("indeed")
    if os.environ.get("CAREERJET_AFFID"):
        active.append("careerjet")
    return {
        "last_run": last_run.isoformat() if last_run else None,
        "leads_found_total": leads_found_total,
        "queries": _load_queries(),
        "sources": active,
    }
