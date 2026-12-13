from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

import models
import schemas
from db import get_db
from services import ai_readiness_scorer, budget, embedding_service, job_searcher, signal_detector
from services.job_scraper import scrape_linkedin_job
from services.noise_gate import run as noise_gate_run

router = APIRouter(prefix="/scraper", tags=["scraper"])


@router.post("/fetch-job")
@budget.run_scoped("api:scraper_fetch_job")
async def fetch_job(payload: dict, db: Session = Depends(get_db)):
    """
    Scrape a LinkedIn job URL and create a lead automatically.
    Body: { "url": "https://www.linkedin.com/jobs/view/..." }
    """
    url = payload.get("url", "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="url is required")

    # Check for duplicate
    existing = db.query(models.Lead).filter(models.Lead.job_url == url).first()
    if existing:
        return {"lead": schemas.LeadRead.model_validate(existing), "created": False}

    data = await scrape_linkedin_job(url)

    if not data["company_name"] or data["company_name"] == "Unknown":
        # LinkedIn blocked — return scraped data for user to fill manually
        return {
            "scraped": data,
            "created": False,
            "message": "LinkedIn blocked automatic scraping. Use the returned data to fill the form manually.",
        }

    raw_jd = data.pop("raw_jd", "")

    # Apply noise gate — blocks consulting firms, recruiters, and SIs
    gate = noise_gate_run(data["company_name"], raw_jd)
    if gate["is_recruiter"]:
        return {
            "created": False,
            "blocked": True,
            "reason": gate["reason"],
            "company": data["company_name"],
        }

    signal = signal_detector.classify_signal(data["job_title"] + " " + raw_jd)
    ai_score = ai_readiness_scorer.score_from_jd(raw_jd)[1] if raw_jd else None

    lead = models.Lead(
        **data,
        raw_jd=raw_jd,
        signal_category=signal,
        ai_readiness_score=ai_score,
        status="DRAFT",
    )
    db.add(lead)
    db.flush()

    if raw_jd:
        try:
            lead.jd_embedding = embedding_service.embed(raw_jd, "lead_embedding")
        except budget.BudgetExceeded:
            raise
        except Exception:
            pass

    db.commit()
    db.refresh(lead)
    return {"lead": schemas.LeadRead.model_validate(lead), "created": True}


@router.post("/run")
@budget.run_scoped("api:scraper_run")
async def run_search(
    location: str = Body("Canada", embed=True),
    country: str = Body("ca", embed=True),
    job_type: str = Body("any", embed=True),
    keywords: str | None = Body(None, embed=True),
):
    """Manually trigger one search cycle with optional location/type/keyword filters."""
    result = await job_searcher.run_search_cycle(
        location=location,
        country=country,
        job_type=job_type,
        keywords=keywords,
    )
    return result


@router.get("/status")
def scraper_status():
    """Return last run time and total leads found by the autonomous searcher."""
    return job_searcher.get_status()


@router.get("/queries")
def get_queries():
    """Return current job search queries."""
    return {"queries": job_searcher.get_queries()}


@router.put("/queries")
def update_queries(payload: dict):
    """Replace job search queries. Body: { \"queries\": [...] }"""
    queries = payload.get("queries", [])
    if not isinstance(queries, list) or not all(isinstance(q, str) for q in queries):
        raise HTTPException(status_code=400, detail="queries must be a list of strings")
    if len(queries) == 0:
        raise HTTPException(status_code=400, detail="At least one query is required")
    updated = job_searcher.set_queries([q.strip() for q in queries if q.strip()])
    return {"queries": updated}
