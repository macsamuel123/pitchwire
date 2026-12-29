import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException
from sqlalchemy.orm import Session

import models
import schemas
from db import get_db
from services import (
    budget,
    dedupe,
    embedding_service,
    job_searcher,
    llm,
    noise_gate,
    signal_detector,
    web_leads,
)
from services.job_scraper import scrape_linkedin_job

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/scraper", tags=["scraper"])

RUN_NAME = "api:scraper_run"


@router.post("/fetch-job")
@budget.run_scoped("api:scraper_fetch_job")
async def fetch_job(payload: dict, db: Session = Depends(get_db)):
    """Scrape one job URL and create a lead. Body: { "url": "https://..." }"""
    url = payload.get("url", "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="url is required")

    existing = db.query(models.Lead).filter(models.Lead.job_url == url).first()
    if existing:
        return {"lead": schemas.LeadRead.model_validate(existing), "created": False}

    data = await scrape_linkedin_job(url)
    if not data["company_name"] or data["company_name"] == "Unknown":
        return {
            "scraped": data,
            "created": False,
            "message": "Automatic scraping was blocked. Use the returned data to fill the form.",
        }

    raw_jd = data.pop("raw_jd", "")
    key = dedupe.lead_key(data["company_name"], data.get("job_url") or url)
    if key and db.query(models.Lead.id).filter(models.Lead.dedupe_key == key).first():
        return {"created": False, "duplicate": True, "company": data["company_name"]}

    posting = noise_gate.Posting(
        company=data["company_name"],
        title=data["job_title"],
        description=raw_jd,
        url=url,
        domain=data.get("company_domain") or "",
    )
    gate = noise_gate.run(db, posting)
    if gate.gated:
        job = {
            "source": data.get("source") or "manual",
            "company": posting.company,
            "title": posting.title,
            "url": url,
        }
        job_searcher.log_gated(db, job, gate, budget.current_run().run_id)
        return {
            "created": False,
            "blocked": True,
            "reason": gate.reason,
            "company": data["company_name"],
        }

    lead = models.Lead(
        **data,
        raw_jd=raw_jd,
        signal_category=signal_detector.classify(f"{data['job_title']} {raw_jd}"),
        dedupe_key=key,
        status="DRAFT",
    )
    if raw_jd and embedding_service.enabled():
        try:
            lead.jd_embedding = embedding_service.embed(raw_jd, "lead_embedding")
        except budget.BudgetExceeded:
            raise
        except Exception:
            logger.exception("Embedding failed for %r", data["company_name"])
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return {"lead": schemas.LeadRead.model_validate(lead), "created": True}


async def _search_in_background(run_id: int, keywords: str | None) -> None:
    try:
        with budget.run_scope(RUN_NAME, run_id=run_id):
            await job_searcher.run_search_cycle(keywords=keywords)
    except budget.BudgetExceeded as exc:
        logger.error("Search run %s stopped: %s", run_id, exc)
    except Exception:
        logger.exception("Search run %s failed", run_id)
    finally:
        llm.flush()


@router.post("/run", status_code=202)
def run_search(
    background: BackgroundTasks,
    keywords: str | None = Body(None, embed=True),
) -> dict[str, int]:
    """Start one search run in the background and return its id straight away.

    ``keywords`` replaces the queries for this run only. Regions, sources and filters come from
    signals.yaml. Poll GET /scraper/runs/{run_id} for status and counts.
    """
    run_id = budget.create_run(RUN_NAME)
    background.add_task(_search_in_background, run_id, keywords)
    return {"run_id": run_id}


async def _web_lanes_in_background(run_id: int, lane: str | None) -> None:
    try:
        with budget.run_scope(web_leads.RUN_NAMES[0], run_id=run_id):
            await web_leads.run(lane)
    except budget.BudgetExceeded as exc:
        logger.error("Web search lanes run %s stopped: %s", run_id, exc)
    except Exception:
        logger.exception("Web search lanes run %s failed", run_id)
    finally:
        llm.flush()


@router.get("/web-lanes")
def web_lanes(db: Session = Depends(get_db)) -> dict[str, Any]:
    """The web search lanes (M60), whether they can run, and the last run."""
    return web_leads.status(db)


@router.post("/web-lanes/run", status_code=202)
def run_web_lanes(
    background: BackgroundTasks,
    lane: str | None = Body(None, embed=True),
) -> dict[str, int]:
    """Start the web search lanes (or one lane) in the background. 409 when they can't run."""
    try:
        web_leads.lanes_to_run(lane)
    except web_leads.LaneError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    run_id = budget.create_run(web_leads.RUN_NAMES[0])
    background.add_task(_web_lanes_in_background, run_id, lane)
    return {"run_id": run_id}


@router.get("/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    run = db.get(models.Run, run_id)
    if run is None or run.name not in job_searcher.SEARCH_RUN_NAMES:
        raise HTTPException(status_code=404, detail=f"Search run {run_id} not found")
    summary = run.summary or {}
    return {
        "run_id": run.id,
        "name": run.name,
        "status": run.status,
        "created_at": run.created_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "counts": summary.get("counts", {}),
        "sources_run": summary.get("sources_run", []),
        "sources_skipped": summary.get("sources_skipped", []),
        "warnings": summary.get("warnings", []),
    }


@router.get("/status")
def scraper_status(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Each source as configured|missing_keys, the active queries and the last run."""
    return job_searcher.get_status(db)


@router.get("/queries")
def get_queries(db: Session = Depends(get_db)) -> dict[str, Any]:
    overrides = job_searcher.get_overrides(db)
    return {
        "queries": overrides or job_searcher.get_queries(db),
        "source": "override" if overrides else "config",
    }


@router.put("/queries")
def update_queries(payload: dict, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Replace the query overrides. Body: { "queries": [...] }. An empty list returns to config."""
    queries = payload.get("queries", [])
    if not isinstance(queries, list) or not all(isinstance(q, str) for q in queries):
        raise HTTPException(status_code=422, detail="queries must be a list of strings")
    cleaned = list(dict.fromkeys(q.strip()[:255] for q in queries if q.strip()))
    job_searcher.set_queries(db, cleaned)
    return get_queries(db)
