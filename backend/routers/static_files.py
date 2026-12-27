"""Generated decks and uploads, served as a normal route so the API token guard applies."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

router = APIRouter(tags=["static"])

# M56: a deck is served from the dashboard's own address (through the proxy), so it runs as its
# own sandboxed origin: it can't read the dashboard's cookies or call its API, can't load
# anything from elsewhere, and can't send anything anywhere. Its only script is the scaffold's
# slide navigation.
FILE_POLICY = (
    "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; "
    "style-src 'unsafe-inline'; img-src 'self' data: https:; font-src data:; "
    "connect-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'self'"
)
FILE_HEADERS = {
    "Content-Security-Policy": FILE_POLICY,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


@router.get("/static/{file_path:path}")
def static_file(file_path: str) -> FileResponse:
    root = STATIC_DIR.resolve()
    target = (root / file_path).resolve()
    if root not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(target, headers=FILE_HEADERS)
