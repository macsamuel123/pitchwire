"""LinkedIn messages for a lead's contact, drafted here and sent by hand (M51)."""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from db import get_db
from services import budget, linkedin_dm, llm
from services.errors import IllegalTransition

router = APIRouter(prefix="/dms", tags=["dms"])


class DmEdit(BaseModel):
    text: str = Field(min_length=1, max_length=5_000)


@router.get("/lead/{lead_id}")
def for_lead(lead_id: int, db: Session = Depends(get_db)) -> Optional[dict[str, Any]]:
    """The lead's LinkedIn message, or null when none has been drafted."""
    try:
        row = linkedin_dm.for_lead(db, lead_id)
    except linkedin_dm.DmNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return linkedin_dm.as_dict(row) if row else None


@router.post("/lead/{lead_id}")
@budget.run_scoped("api:dm_draft")
def draft(lead_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Draft (or redraft) the lead's LinkedIn message."""
    try:
        row = linkedin_dm.draft(db, lead_id)
    except linkedin_dm.DmNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except IllegalTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    finally:
        llm.flush()
    return linkedin_dm.as_dict(row)


@router.patch("/{dm_id}")
def edit(dm_id: int, body: DmEdit, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        row = linkedin_dm.get(db, dm_id)
        linkedin_dm.edit(db, row, body.text)
    except linkedin_dm.DmNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except IllegalTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return linkedin_dm.as_dict(row)


@router.post("/{dm_id}/sent")
def mark_sent(dm_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    """A person sent the message on LinkedIn by hand; record it."""
    try:
        row = linkedin_dm.get(db, dm_id)
        linkedin_dm.mark_sent(db, row)
    except linkedin_dm.DmNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except IllegalTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return linkedin_dm.as_dict(row)
