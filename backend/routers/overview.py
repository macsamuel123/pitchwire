"""The Overview page's data (M30). HTTP only."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

import schemas
from db import get_db
from services import overview as overview_service

router = APIRouter(prefix="/overview", tags=["overview"])


class Actions(BaseModel):
    drafts_to_review: int
    followups_due: int
    unread_replies: int
    filtered: int


class SignalCount(BaseModel):
    key: str
    label: str
    color: str
    count: int


class SystemLine(BaseModel):
    key: str
    label: str
    state: str  # ok | warn | off
    detail: str


class Overview(BaseModel):
    stats: schemas.PipelineStats
    actions: Actions
    signals: list[SignalCount]
    system: list[SystemLine]


@router.get("/", response_model=Overview)
def overview(db: Session = Depends(get_db)) -> Any:
    return overview_service.overview(db)
