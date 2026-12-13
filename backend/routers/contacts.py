from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import models
import schemas
from db import get_db
from services import budget, contact_finder

router = APIRouter(prefix="/contacts", tags=["contacts"])


@router.get("/{lead_id}", response_model=schemas.ContactIntelRead)
def get_contact(lead_id: int, db: Session = Depends(get_db)):
    row = db.query(models.ContactIntel).filter(models.ContactIntel.lead_id == lead_id).first()
    if not row:
        raise HTTPException(status_code=404, detail=f"No contact intel for lead {lead_id}")
    return row


@router.post("/{lead_id}/enrich", response_model=schemas.ContactIntelRead)
@budget.run_scoped("api:contacts_enrich")
async def enrich_contact(lead_id: int, db: Session = Depends(get_db)):
    """Enrich contact details via Apollo.io (Hunter.io fallback)."""
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")
    if not lead.company_domain and not lead.company_name:
        raise HTTPException(status_code=400, detail="Lead has no company name or domain.")

    data = await contact_finder.enrich(lead.company_domain or "", lead.company_name or "")
    if not data:
        raise HTTPException(
            status_code=502,
            detail="No contact found via Apollo, Hunter, or LinkedIn search. Check API keys.",
        )

    # Upsert contact_intel row
    existing = db.query(models.ContactIntel).filter(models.ContactIntel.lead_id == lead_id).first()
    if existing:
        for k, v in data.items():
            setattr(existing, k, v)
        existing.enriched_at = datetime.utcnow()
        row = existing
    else:
        row = models.ContactIntel(lead_id=lead_id, enriched_at=datetime.utcnow(), **data)
        db.add(row)

    # If we found a name via LinkedIn but no email, try Hunter Email Finder
    if not data.get("email") and data.get("first_name") and data.get("last_name"):
        email = await contact_finder.enrich_email_by_name(
            data["first_name"],
            data["last_name"],
            lead.company_domain or "",
            lead.company_name or "",
        )
        if email:
            data["email"] = email
            row.email = email

    # Snapshot onto lead for quick access
    lead.contact_name = f"{data.get('first_name', '')} {data.get('last_name', '')}".strip() or None
    lead.contact_email = data.get("email")
    lead.contact_title = data.get("title")
    lead.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(row)
    return row


@router.get("/", response_model=List[schemas.ContactIntelRead])
def list_contacts(db: Session = Depends(get_db)):
    return db.query(models.ContactIntel).all()
