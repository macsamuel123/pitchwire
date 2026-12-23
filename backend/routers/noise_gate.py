from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import models
import schemas
from db import get_db
from services import noise_gate as noise_gate_service

router = APIRouter(prefix="/blacklist", tags=["noise-gate"])


@router.get("/", response_model=List[schemas.BlacklistRead])
def list_blacklist(db: Session = Depends(get_db)):
    return db.query(models.Blacklist).order_by(models.Blacklist.added_at.desc()).all()


@router.post("/", response_model=schemas.BlacklistCreated, status_code=201)
def add_to_blacklist(body: schemas.BlacklistCreate, db: Session = Depends(get_db)):
    """Block a company, keyword or domain for future searches.

    Existing leads are never changed or deleted. The response lists the open (DRAFT or APPROVED)
    leads the new entry matches, so the operator can reject them (M14-C10).
    """
    entry = models.Blacklist(name=body.name, type=body.type, added_at=datetime.utcnow())
    db.add(entry)
    db.commit()
    db.refresh(entry)
    open_leads = (
        db.query(models.Lead)
        .filter(models.Lead.status.in_([models.LeadStatus.DRAFT, models.LeadStatus.APPROVED]))
        .all()
    )
    matching = [
        lead.id
        for lead in open_leads
        if noise_gate_service.blacklist_match(
            db, lead.company_name, lead.company_domain or "", lead.job_url or ""
        )
        == entry.name
    ]
    return schemas.BlacklistCreated(
        **schemas.BlacklistRead.model_validate(entry).model_dump(), open_lead_ids=matching
    )


@router.delete("/{entry_id}", status_code=204)
def remove_from_blacklist(entry_id: int, db: Session = Depends(get_db)):
    entry = db.get(models.Blacklist, entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Entry not found")
    db.delete(entry)
    db.commit()


log_router = APIRouter(prefix="/noise-gate", tags=["noise-gate"])


@log_router.get("/log", response_model=List[schemas.NoiseGateLogRead])
def noise_gate_log(limit: int = 200, db: Session = Depends(get_db)):
    """Postings kept out by the noise gate, the exclusion list or the competitor list."""
    limit = max(1, min(limit, 1000))
    return db.query(models.NoiseGateLog).order_by(models.NoiseGateLog.id.desc()).limit(limit).all()


@log_router.get("/rules")
def noise_gate_rules() -> dict[str, object]:
    """The rules from the config's signals.yaml (read-only; edit the file to change them)."""
    from consultancy.loader import get_config

    signals = get_config().signals
    gate = signals.noise_gate
    return {
        "excluded_companies": list(signals.excluded_companies),
        "competitors": list(signals.competitors),
        "staffing_agencies": list(gate.staffing_agencies),
        "recruiter_terms": list(gate.recruiter_terms),
        "domain_patterns": list(gate.domain_patterns),
        "llm_layer": {
            "enabled": gate.llm_layer.enabled,
            "min_confidence": gate.llm_layer.min_confidence,
        },
    }
