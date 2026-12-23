"""The security screen's held items (M55): list them and let a person allow or block each."""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from db import get_db
from services import guard
from services.errors import IllegalTransition

router = APIRouter(prefix="/guard", tags=["guard"])


@router.get("/")
def list_events(
    status: Optional[str] = Query(None), db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    """Held items, newest first; optionally one status (held, allowed, blocked)."""
    if status and status not in (guard.HELD, guard.ALLOWED, guard.BLOCKED):
        raise HTTPException(status_code=422, detail=f"Unknown status {status!r}")
    return [guard.as_dict(r) for r in guard.events(db, status)]


def _review(db: Session, event_id: int, status: str) -> dict[str, Any]:
    try:
        return guard.as_dict(guard.review(db, event_id, status))
    except guard.GuardNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except IllegalTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{event_id}/allow")
def allow(event_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Let this exact text through from now on."""
    return _review(db, event_id, guard.ALLOWED)


@router.post("/{event_id}/block")
def block(event_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Keep this text out; calls with it stay held."""
    return _review(db, event_id, guard.BLOCKED)
