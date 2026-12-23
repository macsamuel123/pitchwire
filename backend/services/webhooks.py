"""Inbound webhooks with their own per-workspace secret (M51).

An engagement service such as Trigify posts new post engagers to
``POST /hooks/engagers/<secret>``. That route skips the API token (``auth.HOOK_PREFIXES``);
the secret in the path decides the workspace instead. Only the secret's SHA-256 is stored, the
secret is shown once when it is made, and replacing or turning it off stops the old one at once.
Each secret may be used at most ``RATE_PER_MINUTE`` times a minute.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import time
from collections import defaultdict, deque

from sqlalchemy import select
from sqlalchemy.orm import Session

import models
import runtime
from consultancy.loader import ConfigError
from services.budget import utcnow

ENGAGERS = "engagers"
PATHS = {ENGAGERS: "/hooks/engagers/"}
RATE_PER_MINUTE = 60
MAX_BODY_BYTES = 1_000_000

_calls: dict[str, deque[float]] = defaultdict(deque)


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def base_url() -> str:
    value = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if value:
        return value
    if runtime.fake_providers():
        return "http://localhost:8000"
    raise ConfigError("PUBLIC_BASE_URL is not set: the webhook link needs the public backend URL")


def status(db: Session, kind: str) -> models.WebhookToken | None:
    return db.scalars(select(models.WebhookToken).where(models.WebhookToken.kind == kind)).first()


def create(db: Session, kind: str) -> str:
    """Make (or replace) the workspace's secret for ``kind``. Returns the full link, once."""
    secret = secrets.token_urlsafe(32)
    row = status(db, kind)
    if row is None:
        row = models.WebhookToken(kind=kind)
        db.add(row)
    row.token_hash = _hash(secret)
    row.hint = secret[-4:]
    row.created_at = utcnow()
    row.last_used_at = None
    db.commit()
    return f"{base_url()}{PATHS[kind]}{secret}"


def remove(db: Session, kind: str) -> None:
    row = status(db, kind)
    if row is not None:
        db.delete(row)
        db.commit()


def resolve(db: Session, kind: str, secret: str) -> models.WebhookToken | None:
    """The token row for this secret, from any workspace. The only cross-workspace read here."""
    if not secret or len(secret) > 200:
        return None
    return db.scalars(
        select(models.WebhookToken)
        .where(models.WebhookToken.kind == kind)
        .where(models.WebhookToken.token_hash == _hash(secret))
        .execution_options(all_workspaces=True)
    ).first()


def allow(token_hash: str, now: float | None = None) -> bool:
    """At most RATE_PER_MINUTE calls a minute per secret."""
    now = time.monotonic() if now is None else now
    recent = _calls[token_hash]
    while recent and now - recent[0] > 60:
        recent.popleft()
    if len(recent) >= RATE_PER_MINUTE:
        return False
    recent.append(now)
    return True
