from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import models
import schemas
from db import get_db

router = APIRouter(prefix="/blacklist", tags=["noise-gate"])


@router.get("/", response_model=List[schemas.BlacklistRead])
def list_blacklist(db: Session = Depends(get_db)):
    return db.query(models.Blacklist).order_by(models.Blacklist.added_at.desc()).all()


@router.post("/", response_model=schemas.BlacklistRead, status_code=201)
def add_to_blacklist(body: schemas.BlacklistCreate, db: Session = Depends(get_db)):
    entry = models.Blacklist(name=body.name, type=body.type, added_at=datetime.utcnow())
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


@router.delete("/{entry_id}", status_code=204)
def remove_from_blacklist(entry_id: int, db: Session = Depends(get_db)):
    entry = db.get(models.Blacklist, entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Entry not found")
    db.delete(entry)
    db.commit()
