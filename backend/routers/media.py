import shutil
from datetime import datetime
from pathlib import Path
from typing import List, Literal

from fastapi import APIRouter, Body, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

import models
import schemas
from db import get_db
from services import (
    budget,
    deck_generator,
    pitch_generator,
    vector_search,
)

router = APIRouter(prefix="/media", tags=["media"])

_ALLOWED_SUFFIXES = {".pdf", ".pptx", ".ppt", ".docx", ".doc", ".key"}


# ── Pitch generation ──────────────────────────────────────────────────────────


@router.post("/leads/{lead_id}/generate-pitch")
@budget.run_scoped("api:generate_pitch")
async def generate_pitch(
    lead_id: int,
    cta_type: str = Body("dashboard_demo", embed=True),
    db: Session = Depends(get_db),
):
    """Generate a pitch email using Claude and save it onto the lead."""
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")

    # Find matching capabilities via vector similarity
    cap_names: List[str] = []
    if lead.jd_embedding is not None:
        similar = vector_search.find_similar_capabilities(db, lead.jd_embedding, top_k=3)
        cap_names = [f"{c.asset_name}: {c.description}" for c in similar]

    try:
        pitch_text = pitch_generator.generate_pitch(
            company_name=lead.company_name,
            job_title=lead.job_title,
            pain_point_summary=lead.pain_point_summary or "",
            matched_capabilities=cap_names,
            cta_type=cta_type,
            contact_name=lead.contact_name,
        )
    except budget.BudgetExceeded:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Claude API error: {e}")

    lead.draft_pitch_text = pitch_text
    lead.updated_at = datetime.utcnow()
    db.commit()
    return {"lead_id": lead_id, "draft_pitch_text": pitch_text}


# ── Pitch decks ───────────────────────────────────────────────────────────────


@router.post("/leads/{lead_id}/decks", response_model=schemas.PitchDeckRead, status_code=201)
@budget.run_scoped("api:decks_create")
async def create_deck(
    lead_id: int,
    provider: Literal["claude"] = Body("claude", embed=True),
    db: Session = Depends(get_db),
):
    """Generate an HTML pitch deck with Claude. "claude" is the only provider; others get 422."""
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")

    pain = lead.pain_point_summary or "data modernisation challenges"

    # Pull matched capabilities for richer deck context
    cap_dicts: List[dict] = []
    if lead.jd_embedding is not None:
        similar = vector_search.find_similar_capabilities(db, lead.jd_embedding, top_k=2)
        cap_dicts = [{"asset_name": c.asset_name, "description": c.description} for c in similar]

    deck_url, error = deck_generator.generate_claude_deck(
        company_name=lead.company_name,
        pain_point=pain,
        job_title=lead.job_title or "",
        tech_stack=lead.tech_stack or [],
        capabilities=cap_dicts,
        contact_name=lead.contact_name,
    )

    deck = models.PitchDeck(
        lead_id=lead_id,
        provider="claude",
        title=f"{lead.company_name} — Data Partnership Proposal",
        status=models.DeckStatus.READY if deck_url else models.DeckStatus.FAILED,
        deck_url=deck_url,
        error_message=error,
        completed_at=datetime.utcnow() if deck_url else None,
    )
    db.add(deck)
    db.commit()
    db.refresh(deck)
    return deck


@router.get("/leads/{lead_id}/decks", response_model=List[schemas.PitchDeckRead])
def list_decks(lead_id: int, db: Session = Depends(get_db)):
    return db.query(models.PitchDeck).filter(models.PitchDeck.lead_id == lead_id).all()


@router.post("/leads/{lead_id}/upload-deck", response_model=schemas.PitchDeckRead, status_code=201)
async def upload_deck(lead_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Upload a custom pitch deck (PDF, PPTX, DOCX, KEY) for this lead."""
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in _ALLOWED_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Allowed: PDF, PPTX, DOCX, KEY.",
        )

    decks_dir = Path(__file__).parent.parent / "static" / "decks"
    decks_dir.mkdir(parents=True, exist_ok=True)

    # One uploaded deck per lead — overwrite previous upload
    dest = decks_dir / f"lead_{lead_id}{suffix}"
    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)

    deck_url = f"/static/decks/lead_{lead_id}{suffix}"
    now = datetime.utcnow()

    existing = (
        db.query(models.PitchDeck)
        .filter(models.PitchDeck.lead_id == lead_id, models.PitchDeck.provider == "upload")
        .first()
    )
    if existing:
        existing.deck_url = deck_url
        existing.title = file.filename
        existing.status = models.DeckStatus.READY
        existing.completed_at = now
        deck = existing
    else:
        deck = models.PitchDeck(
            lead_id=lead_id,
            provider="upload",
            title=file.filename,
            status=models.DeckStatus.READY,
            deck_url=deck_url,
            completed_at=now,
        )
        db.add(deck)

    db.commit()
    db.refresh(deck)
    return deck
