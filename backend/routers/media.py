import shutil
from datetime import datetime
from pathlib import Path
from typing import List, Literal

from fastapi import APIRouter, Body, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

import models
import schemas
from consultancy.loader import get_config
from db import get_db
from services import (
    budget,
    deck_generator,
    pitch_generator,
    vector_search,
)
from services.pitch_generator import CaseStudyMatch

router = APIRouter(prefix="/media", tags=["media"])

_ALLOWED_SUFFIXES = {".pdf", ".pptx", ".ppt", ".docx", ".doc", ".key"}


def _capability_matches(db: Session, lead: models.Lead, top_k: int) -> List[CaseStudyMatch]:
    """Capabilities most similar to the lead's job description. M10 replaces this with the
    case-study matcher built on case_studies.json."""
    if lead.jd_embedding is None:
        return []
    similar = vector_search.find_similar_capabilities(db, lead.jd_embedding, top_k=top_k)
    return [
        CaseStudyMatch(title=c.asset_name, summary=c.description or "", url=c.url or "")
        for c in similar
    ]


# ── Pitch generation ──────────────────────────────────────────────────────────


@router.post("/leads/{lead_id}/generate-pitch")
@budget.run_scoped("api:generate_pitch")
async def generate_pitch(
    lead_id: int,
    cta_type: str = Body("dashboard_demo", embed=True),
    db: Session = Depends(get_db),
):
    """Write a pitch email for the lead and save it as its draft. LLM failures return 502."""
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")

    matches = _capability_matches(db, lead, top_k=get_config().company.matching.top_n)
    pitch_text = pitch_generator.generate(lead, matches, cta_type=cta_type)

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

    matches = _capability_matches(db, lead, top_k=get_config().company.matching.top_n)
    deck_url, error = deck_generator.generate(lead, matches)

    deck = models.PitchDeck(
        lead_id=lead_id,
        provider="claude",
        title=f"{lead.company_name} · proposal from {get_config().company.name}",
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
