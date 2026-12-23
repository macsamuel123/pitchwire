"""Email verification: can this address receive mail? (M20)

The answer is stored per address in ``email_verifications`` and read by the compliance rule
``require_verified_email``. The check goes through ``paid_api`` as an enrichment call, so the
provider allow-list (M16) and the enrichment caps apply.

Statuses:

- ``valid``: the mailbox exists (a personal webmail box counts).
- ``accept_all``: the domain accepts every address, so this one can't be confirmed.
- ``invalid``: the mailbox doesn't exist, or it is a disposable address.
- ``unknown``: no answer: no provider configured, the check is still running, or it failed.

Definite answers are reused for ``CACHE_DAYS``. ``unknown`` is stored but never reused, so the
next send or click checks again.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from services import credentials, paid_api, providers
from services.errors import ProviderError

logger = logging.getLogger(__name__)

PROVIDER = "hunter"
KEY_ENV = "HUNTER_API_KEY"
URL = "https://api.hunter.io/v2/email-verifier"
CACHE_DAYS = 30
STATUSES = ("valid", "accept_all", "invalid", "unknown")

# Hunter's statuses → ours.
_MAP = {
    "valid": "valid",
    "webmail": "valid",
    "accept_all": "accept_all",
    "invalid": "invalid",
    "disposable": "invalid",
    "unknown": "unknown",
}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def normalise(email: str) -> str:
    return email.strip().lower()


def configured() -> bool:
    """A key is set and the provider is on the enrichment allow-list."""
    return bool(credentials.get(KEY_ENV)) and providers.is_allowed(PROVIDER, "enrichment")


def latest(db: Session, email: str) -> models.EmailVerification | None:
    """The stored result for an address, fresh or not."""
    return db.execute(
        select(models.EmailVerification).where(models.EmailVerification.email == normalise(email))
    ).scalar_one_or_none()


def is_fresh(row: models.EmailVerification | None, now: datetime | None = None) -> bool:
    """A definite answer younger than CACHE_DAYS."""
    if row is None or row.status == "unknown":
        return False
    return (now or _now()) - _aware(row.verified_at) < timedelta(days=CACHE_DAYS)


def _store(
    db: Session, email: str, status: str, provider: str = PROVIDER
) -> models.EmailVerification:
    row = latest(db, email)
    if row is None:
        row = models.EmailVerification(email=normalise(email))
        db.add(row)
    row.status = status
    row.provider = provider
    row.verified_at = _now()
    db.commit()
    db.refresh(row)
    return row


async def _ask_provider(email: str) -> str:
    async with paid_api.client(PROVIDER, paid_api.ENRICH, timeout=20) as client:
        try:
            response = await client.get(
                URL, params={"email": email, "api_key": credentials.get(KEY_ENV)}
            )
        except Exception as exc:  # network failure
            raise ProviderError(f"Email verification failed: {type(exc).__name__}") from exc
    if response.status_code == 202:  # Hunter is still checking
        return "unknown"
    if response.status_code >= 400:
        raise ProviderError(f"Email verification failed: HTTP {response.status_code}")
    try:
        raw = str(response.json().get("data", {}).get("status") or "unknown").lower()
    except ValueError as exc:
        raise ProviderError("Email verification failed: the reply was not JSON") from exc
    return _MAP.get(raw, "unknown")


async def verify(db: Session, email: str, *, force: bool = False) -> models.EmailVerification:
    """Check an address, reusing a fresh definite answer unless ``force``.

    With no provider configured the result is ``unknown`` and no HTTP call is made. A provider
    failure stores ``unknown`` and raises ProviderError. Needs a budget run scope.
    """
    address = normalise(email)
    if not EMAIL_RE.match(address):
        return _store(db, address, "invalid", provider="format")
    cached = latest(db, address)
    if not force and is_fresh(cached):
        assert cached is not None
        return cached
    if not configured():
        logger.info("Email verification is not configured; %s stays unknown", PROVIDER)
        return _store(db, address, "unknown", provider="none")
    db.commit()  # release the read transaction before the paid call writes a usage row
    try:
        status = await _ask_provider(address)
    except ProviderError:
        _store(db, address, "unknown")
        raise
    return _store(db, address, status)
