"""GET /spend: LLM spend, caps and paid-API calls for the Spend view (M5)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from db import get_db
from services import spend

router = APIRouter(prefix="/spend", tags=["spend"])


@router.get("")
def get_spend(db: Session = Depends(get_db)) -> spend.SpendSummary:
    return spend.summary(db)
