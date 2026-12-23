"""Workspace settings for the dashboard and the setup wizard (M33).

GET returns every section plus the read-only compliance view. PUT saves one editable section;
an invalid section returns 422 with the config check's message and stores nothing. There is
no route that changes compliance.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from consultancy.loader import get_config
from db import get_db
from services import workspace

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/")
def get_settings(db: Session = Depends(get_db)) -> dict[str, Any]:
    return workspace.view(get_config(), workspace.setup_complete(db))


@router.put("/{section}")
def put_section(
    section: str, value: dict[str, Any] = Body(...), db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        config = workspace.save(db, section, value)
    except workspace.UnknownSection:
        raise HTTPException(404, f"No editable settings section {section!r}") from None
    except workspace.SettingsInvalid as exc:
        raise HTTPException(422, str(exc)) from None
    return workspace.view(config, workspace.setup_complete(db))


@router.post("/setup-complete")
def setup_complete(db: Session = Depends(get_db)) -> dict[str, Any]:
    workspace.complete_setup(db)
    return workspace.view(get_config(), True)
