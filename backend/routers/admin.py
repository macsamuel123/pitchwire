"""Workspace creation for open sign-up (M42).

Only the dashboard's server calls this, when someone signs up without an invite link: it
creates their workspace and stores the id on their account. The browser can't reach it: the
proxy refuses ``admin/`` paths, and this router answers 404 to any request that names a
workspace (the proxy always does).
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from sqlalchemy.orm import Session

import models
import tenancy
from db import get_db


def _server_only(request: Request) -> None:
    if tenancy.HEADER in request.headers:
        raise HTTPException(404, "Not Found")


router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(_server_only)])

MAX_NAME = 120


@router.post("/workspaces", status_code=201)
def create_workspace(
    name: str = Body("", embed=True), db: Session = Depends(get_db)
) -> dict[str, object]:
    clean = " ".join(name.split())[:MAX_NAME] or "New workspace"
    row = models.Workspace(name=clean, created_at=datetime.now(timezone.utc))
    db.add(row)
    db.commit()
    return {"id": row.id, "name": row.name}
