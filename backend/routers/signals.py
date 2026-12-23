"""Buying signals and the signal feed (M49), and open public tenders (M50)."""

import logging
from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

import tenancy
from db import get_db
from services import budget, buying_signals, llm

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/signals", tags=["signals"])


def _one(db: Session, row: Any) -> dict[str, Any]:
    return buying_signals.describe(db, [row])[0]


@router.get("/")
def list_signals(
    kind: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """The feed: newest first, optionally one kind and one status."""
    if kind and kind not in buying_signals.KINDS:
        raise HTTPException(status_code=422, detail=f"Unknown kind: {kind}")
    if status and status not in buying_signals.STATUSES:
        raise HTTPException(status_code=422, detail=f"Unknown status: {status}")
    return buying_signals.describe(db, buying_signals.feed(db, kind, status, limit))


@router.get("/tenders")
def open_tenders(
    limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    """Public tenders still open for bids, soonest deadline first."""
    return buying_signals.describe(db, buying_signals.open_tenders(db, limit))


@router.get("/lead/{lead_id}")
def lead_signals(lead_id: int, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    import models

    lead = db.get(models.Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")
    return buying_signals.describe(db, buying_signals.for_lead(db, lead))


@router.post("/refresh")
@budget.run_scoped("api:signals_refresh")
async def refresh() -> dict[str, Any]:
    """Check every signal source now."""
    return await buying_signals.run_cycle()


@router.post("/{signal_id}/lead")
@budget.run_scoped("api:signal_lead")
def add_to_pipeline(
    signal_id: int, background: BackgroundTasks, db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Put the signal's company into the pipeline (a new lead, or the one it already has)."""
    try:
        added = buying_signals.add_to_pipeline(db, signal_id)
    except buying_signals.SignalNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if added.gated_reason is not None:
        raise HTTPException(
            status_code=409, detail=f"The noise gate turned this company away: {added.gated_reason}"
        )
    if added.created and added.lead_id is not None:
        background.add_task(_run_pipeline, tenancy.current(), added.lead_id)
    return _one(db, added.signal)


async def _run_pipeline(workspace_id: int, lead_id: int) -> None:
    """Contact, scoring and the draft for a lead made from a signal, after the response."""
    try:
        with tenancy.use(workspace_id), budget.run_scope("api:signal_lead"):
            await buying_signals.run_new_lead(lead_id)
    except budget.BudgetExceeded as exc:
        logger.error("Pipeline for lead %s stopped: %s", lead_id, exc)
    except Exception:
        logger.exception("Pipeline for lead %s failed", lead_id)
    finally:
        llm.flush()


@router.post("/{signal_id}/dismiss")
def dismiss(signal_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return _one(db, buying_signals.dismiss(db, signal_id))
    except buying_signals.SignalNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
