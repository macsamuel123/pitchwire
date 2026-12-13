"""Generated decks and uploads, served as a normal route so the API token guard applies."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

router = APIRouter(tags=["static"])


@router.get("/static/{file_path:path}")
def static_file(file_path: str) -> FileResponse:
    root = STATIC_DIR.resolve()
    target = (root / file_path).resolve()
    if root not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(target)
