"""Settings → Connections (M38): API keys and the mailbox.

Values are write-only from the dashboard: GET returns whether each field is set (and the last
four characters of secrets), never the value. A saved value replaces the env var of the same
name; saving "" forgets it.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from db import get_db
from services import credentials, email_sender, inbox, llm, providers

router = APIRouter(prefix="/connections", tags=["connections"])


@router.get("/")
def list_connections() -> list[dict[str, Any]]:
    return credentials.view()


@router.put("/{key}")
def save_connection(
    key: str, values: dict[str, Any] = Body(...), db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    try:
        credentials.save(db, key, values)
    except credentials.UnknownConnection:
        raise HTTPException(404, f"No connection {key!r}") from None
    except credentials.CredentialsError as exc:
        raise HTTPException(422, str(exc)) from None
    return credentials.view()


@router.delete("/{key}")
def remove_connection(key: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    try:
        credentials.remove(db, key)
    except credentials.UnknownConnection:
        raise HTTPException(404, f"No connection {key!r}") from None
    except credentials.CredentialsError as exc:
        raise HTTPException(422, str(exc)) from None
    return credentials.view()


@router.post("/{key}/test")
def test_connection(key: str) -> dict[str, Any]:
    if key not in credentials.BY_KEY:
        raise HTTPException(404, f"No connection {key!r}")
    try:
        if key in ("anthropic", "openai"):
            ok, message = llm.check_key(key)
        elif key == "mailbox":
            ok, message = email_sender.check_login()
            if ok:
                imap_ok, imap_message = inbox.check_login()
                ok, message = imap_ok, f"{message} {imap_message}"
        else:
            raise HTTPException(400, f"{credentials.BY_KEY[key].label} is checked on its next use.")
    except providers.ProviderNotAllowed as exc:
        return {"ok": False, "message": str(exc)}
    return {"ok": ok, "message": message}
