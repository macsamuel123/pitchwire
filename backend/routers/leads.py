from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

import models
import schemas
from db import get_db
from services import budget, dedupe, embedding_service, matcher, scorer, signal_detector

router = APIRouter(prefix="/leads", tags=["leads"])


@router.get("/stats", response_model=schemas.PipelineStats)
def get_pipeline_stats(db: Session = Depends(get_db)):
    from sqlalchemy import func

    rows = db.query(models.Lead.status, func.count()).group_by(models.Lead.status).all()
    counts = {status.value.lower(): count for status, count in rows}
    total = db.query(func.count(models.Lead.id)).scalar() or 0
    return schemas.PipelineStats(total=total, **counts)


@router.get("/", response_model=List[schemas.LeadRead])
def list_leads(
    status: Optional[str] = Query(None),
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    q = db.query(models.Lead)
    if status:
        try:
            q = q.filter(models.Lead.status == models.LeadStatus(status.upper()))
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
    return q.order_by(models.Lead.created_at.desc()).offset(skip).limit(limit).all()


def _detail(db: Session, lead: models.Lead) -> schemas.LeadDetail:
    detail = schemas.LeadDetail.model_validate(lead)
    detail.case_study_matches = [
        schemas.CaseStudyMatchRead(
            capability_id=m.capability_id,
            rank=m.rank,
            similarity_milli=m.similarity_milli,
            title=m.capability.asset_name,
            url=m.capability.url,
            outcome=m.capability.outcome,
        )
        for m in matcher.stored(db, lead.id)
    ]
    stored_score = scorer.latest(db, lead.id)
    detail.score = (
        schemas.LeadScoreRead.model_validate(scorer.describe(stored_score))
        if stored_score
        else None
    )
    return detail


def _get_or_404(db: Session, lead_id: int) -> models.Lead:
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")
    return lead


@router.get("/{lead_id}", response_model=schemas.LeadDetail)
def get_lead(lead_id: int, db: Session = Depends(get_db)):
    """The lead plus its stored case-study matches and its score under the active pack."""
    return _detail(db, _get_or_404(db, lead_id))


@router.post("/{lead_id}/score", response_model=schemas.LeadDetail)
@budget.run_scoped("api:leads_score")
def score_lead(lead_id: int, db: Session = Depends(get_db)):
    """Score the lead with the active pack. A bad model reply leaves it unscored (stage failed)."""
    lead = _get_or_404(db, lead_id)
    scorer.score(db, lead)
    return _detail(db, lead)


def _reject_duplicate(db: Session, key: str | None, lead_id: int | None = None) -> None:
    """409 when another lead already has this company and job URL (M12-C9)."""
    if key is None:
        return
    query = db.query(models.Lead.id).filter(models.Lead.dedupe_key == key)
    if lead_id is not None:
        query = query.filter(models.Lead.id != lead_id)
    existing = query.first()
    if existing:
        raise HTTPException(
            status_code=409, detail=f"Lead {existing[0]} already has this company and job URL"
        )


@router.post("/", response_model=schemas.LeadRead, status_code=201)
@budget.run_scoped("api:leads_create")
def create_lead(body: schemas.LeadCreate, db: Session = Depends(get_db)):
    lead = models.Lead(**body.model_dump(exclude={"raw_jd"}), raw_jd=body.raw_jd)
    lead.dedupe_key = dedupe.lead_key(lead.company_name, lead.job_url)
    _reject_duplicate(db, lead.dedupe_key)
    if not lead.signal_category:
        lead.signal_category = signal_detector.classify(f"{lead.job_title} {body.raw_jd or ''}")

    # Auto-embed JD if OPENAI_API_KEY is set
    if body.raw_jd:
        try:
            lead.jd_embedding = embedding_service.embed(body.raw_jd, "lead_embedding")
        except budget.BudgetExceeded:
            raise
        except Exception:
            pass

    db.add(lead)
    db.commit()
    db.refresh(lead)
    matcher.match(db, lead)
    db.refresh(lead)
    return lead


@router.patch("/{lead_id}", response_model=schemas.LeadRead)
def update_lead(lead_id: int, body: schemas.LeadCreate, db: Session = Depends(get_db)):
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(lead, field, value)
    key = dedupe.lead_key(lead.company_name, lead.job_url)
    if key != lead.dedupe_key:
        _reject_duplicate(db, key, lead.id)
        lead.dedupe_key = key
    lead.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(lead)
    return lead


@router.post("/{lead_id}/approve", response_model=schemas.LeadActionResponse)
def approve_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")
    if lead.status == models.LeadStatus.SENT:
        raise HTTPException(status_code=400, detail="Lead has already been sent")
    lead.status = models.LeadStatus.APPROVED
    lead.updated_at = datetime.utcnow()
    db.commit()
    return schemas.LeadActionResponse(
        id=lead_id,
        status=models.LeadStatus.APPROVED,
        message=f"Pitch for '{lead.company_name}' approved.",
    )


@router.post("/{lead_id}/reject", response_model=schemas.LeadActionResponse)
def reject_lead(
    lead_id: int,
    body: schemas.LeadRejectRequest = schemas.LeadRejectRequest(),
    db: Session = Depends(get_db),
):
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")
    lead.status = models.LeadStatus.REJECTED
    lead.rejection_reason = body.reason
    lead.updated_at = datetime.utcnow()
    db.commit()
    return schemas.LeadActionResponse(
        id=lead_id,
        status=models.LeadStatus.REJECTED,
        message=f"Lead '{lead.company_name}' rejected.",
    )


@router.delete("/{lead_id}", status_code=204)
def delete_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")
    db.delete(lead)
    db.commit()
