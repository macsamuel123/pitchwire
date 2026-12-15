from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

import models
import schemas
from db import get_db
from services import ai_readiness_scorer, budget, embedding_service, matcher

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


@router.get("/{lead_id}", response_model=schemas.LeadDetail)
def get_lead(lead_id: int, db: Session = Depends(get_db)):
    """The lead plus its stored case-study matches, best first."""
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")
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
        for m in matcher.stored(db, lead_id)
    ]
    return detail


@router.post("/", response_model=schemas.LeadRead, status_code=201)
@budget.run_scoped("api:leads_create")
def create_lead(body: schemas.LeadCreate, db: Session = Depends(get_db)):
    lead = models.Lead(**body.model_dump(exclude={"raw_jd"}), raw_jd=body.raw_jd)

    # Auto-score AI readiness from JD if raw_jd provided
    if body.raw_jd:
        try:
            _, overall, tier, signals = ai_readiness_scorer.score_from_jd(body.raw_jd)
            lead.ai_readiness_score = overall
        except budget.BudgetExceeded:
            raise
        except Exception:
            pass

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
