"""Suppression list and the public unsubscribe link (M15)."""

from __future__ import annotations

import html
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, model_validator
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from db import get_db
from services import compliance

router = APIRouter(prefix="/suppressions", tags=["suppressions"])
unsubscribe_router = APIRouter(tags=["unsubscribe"])


class SuppressionCreate(BaseModel):
    email: Optional[str] = None
    domain: Optional[str] = None
    reason: Optional[str] = None

    @model_validator(mode="after")
    def _one_target(self) -> SuppressionCreate:
        if bool(self.email) == bool(self.domain):
            raise ValueError("Give exactly one of email or domain")
        if self.email and "@" not in self.email:
            raise ValueError("email must be an address")
        return self


class SuppressionRead(BaseModel):
    id: int
    email: Optional[str] = None
    domain: Optional[str] = None
    source: str
    reason: Optional[str] = None
    created_at: datetime
    model_config = {"from_attributes": True}


@router.get("/", response_model=List[SuppressionRead])
def list_suppressions(db: Session = Depends(get_db)):
    return db.query(models.Suppression).order_by(models.Suppression.id.desc()).all()


@router.post("/", response_model=SuppressionRead, status_code=201)
def add_suppression(body: SuppressionCreate, db: Session = Depends(get_db)):
    row = compliance.suppress(db, body.email, body.domain, "manual", body.reason or "Added by hand")
    db.commit()
    db.refresh(row)
    return row


@router.delete("/{suppression_id}", status_code=204)
def remove_suppression(suppression_id: int, db: Session = Depends(get_db)):
    row = db.get(models.Suppression, suppression_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Suppression not found")
    db.delete(row)
    db.commit()


@unsubscribe_router.get("/unsubscribe", response_class=HTMLResponse)
def unsubscribe(token: str = Query(...), db: Session = Depends(get_db)):
    """The link in every email's footer. Public: it needs no API token, only a valid signature."""
    address = compliance.verify_token(token)
    if address is None:
        raise HTTPException(status_code=400, detail="This unsubscribe link is not valid")
    compliance.suppress(db, address, None, "unsubscribe", "Unsubscribed from an email link")
    db.commit()
    name = html.escape(get_config().company.name)
    return HTMLResponse(
        "<!doctype html><meta charset='utf-8'><title>Unsubscribed</title>"
        "<body style='font-family:system-ui;max-width:32rem;margin:4rem auto;padding:0 1rem'>"
        f"<h1>You're unsubscribed</h1><p>{name} won't email {html.escape(address)} again.</p>"
        "</body>"
    )
