"""Inbound webhooks (M51): an engagement service such as Trigify posts new post engagers here.

No API token: the secret in the path picks the workspace (see ``services/webhooks.py``). A
request carrying ``X-Workspace-Id`` is refused, so the dashboard's proxy can't be used to aim
one workspace's secret at another.
"""

import json
import logging
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

import tenancy
from db import get_db
from services import buying_signals, webhooks
from services.budget import utcnow

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/hooks", tags=["hooks"])


@router.post("/engagers/{secret}")
async def engagers(
    secret: str,
    request: Request,
    post_url: Optional[str] = Query(None, max_length=512),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """New post engagers as JSON: one object, a list, or a list under ``data`` (or similar)."""
    if request.headers.get(tenancy.HEADER):
        raise HTTPException(status_code=400, detail="This route takes no workspace header")
    row = webhooks.resolve(db, webhooks.ENGAGERS, secret)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    if not webhooks.allow(row.token_hash):
        raise HTTPException(status_code=429, detail="Too many requests; try again in a minute")
    body = await request.body()
    if len(body) > webhooks.MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="The body is over 1 MB")
    try:
        records = buying_signals.engager_records_from_json(json.loads(body or b"null"))
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail=f"Not usable JSON: {exc}") from exc
    workspace_id = row.workspace_id
    with tenancy.use(workspace_id):
        result = buying_signals.import_engager_records(db, records, post_url, first_row=1)
        row.last_used_at = utcnow()
        db.commit()
    logger.info(
        "Engager webhook for workspace %s: %s rows, %s added, %s repeats, %s skipped",
        workspace_id,
        result.rows,
        result.added,
        result.duplicates,
        result.skipped,
    )
    return {
        "rows": result.rows,
        "added": result.added,
        "duplicates": result.duplicates,
        "skipped": result.skipped,
        "skipped_reasons": result.skipped_reasons,
    }
