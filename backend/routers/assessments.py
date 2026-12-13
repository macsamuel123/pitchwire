from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import models
import schemas
from db import get_db
from services import ai_readiness_scorer, maturity_assessor

router = APIRouter(prefix="/assessments", tags=["assessments"])


# ── Maturity Assessments ──────────────────────────────────────────────────────


@router.get("/maturity", response_model=List[schemas.MaturityAssessmentRead])
def list_maturity(db: Session = Depends(get_db)):
    return (
        db.query(models.MaturityAssessment)
        .order_by(models.MaturityAssessment.assessed_at.desc())
        .all()
    )


@router.get("/maturity/{lead_id}", response_model=schemas.MaturityAssessmentRead)
def get_maturity(lead_id: int, db: Session = Depends(get_db)):
    row = (
        db.query(models.MaturityAssessment)
        .filter(models.MaturityAssessment.lead_id == lead_id)
        .order_by(models.MaturityAssessment.assessed_at.desc())
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail=f"No maturity assessment for lead {lead_id}")
    return row


@router.post("/maturity", response_model=schemas.MaturityAssessmentRead, status_code=201)
def create_maturity(body: schemas.MaturityAssessmentCreate, db: Session = Depends(get_db)):
    lead = db.get(models.Lead, body.lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {body.lead_id} not found")

    scores_dict = body.dimension_scores.model_dump()
    overall, level, label = maturity_assessor.score(scores_dict)

    assessment = models.MaturityAssessment(
        lead_id=body.lead_id,
        dimension_scores=scores_dict,
        overall_score=overall,
        maturity_level=level,
        maturity_label=label,
        notes=body.notes,
        assessed_at=datetime.utcnow(),
    )
    db.add(assessment)

    # Snapshot score onto lead
    lead.data_maturity_score = overall
    lead.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(assessment)
    return assessment


@router.get("/maturity/{lead_id}/gaps")
def maturity_gaps(lead_id: int, db: Session = Depends(get_db)):
    """Return capability recommendations based on dimension gap analysis."""
    row = (
        db.query(models.MaturityAssessment)
        .filter(models.MaturityAssessment.lead_id == lead_id)
        .order_by(models.MaturityAssessment.assessed_at.desc())
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail=f"No maturity assessment for lead {lead_id}")
    gaps = maturity_assessor.gap_recommendations(row.dimension_scores)
    return {"lead_id": lead_id, "gaps": gaps}


# ── AI Readiness Scores ───────────────────────────────────────────────────────


@router.get("/ai-readiness", response_model=List[schemas.AIReadinessScoreRead])
def list_ai_readiness(db: Session = Depends(get_db)):
    return (
        db.query(models.AIReadinessScore).order_by(models.AIReadinessScore.scored_at.desc()).all()
    )


@router.post(
    "/ai-readiness/{lead_id}", response_model=schemas.AIReadinessScoreRead, status_code=201
)
def score_ai_readiness(lead_id: int, db: Session = Depends(get_db)):
    """Auto-score AI readiness from the lead's raw JD."""
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")
    if not lead.raw_jd:
        raise HTTPException(status_code=400, detail="Lead has no raw JD to score")

    dim_scores, overall, tier, signals = ai_readiness_scorer.score_from_jd(lead.raw_jd)

    row = models.AIReadinessScore(
        lead_id=lead_id,
        dimension_scores=dim_scores,
        overall_score=overall,
        readiness_tier=tier,
        signals_found=signals,
        scored_at=datetime.utcnow(),
    )
    db.add(row)

    # Snapshot onto lead
    lead.ai_readiness_score = overall
    lead.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(row)
    return row
