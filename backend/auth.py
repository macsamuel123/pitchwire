"""Shared bearer-token guard for the backend (M4).

Every route requires ``Authorization: Bearer <API_TOKEN>`` except ``GET /health``,
``GET /unsubscribe`` and ``POST /hooks/engagers/<secret>`` (M51), where an engagement service
such as Trigify sends new post engagers; that one is guarded by its own per-workspace secret.
The guard is an app-wide dependency, so new routes inherit it. Tokens are compared with
``hmac.compare_digest``. The browser never holds the token: it calls the Next.js proxy
(``frontend/app/api/backend``), which adds the header on the server.
"""

from __future__ import annotations

import hmac
import os

from fastapi import HTTPException, Request, status

import runtime

MIN_TOKEN_LENGTH = 32
EXEMPT = frozenset({("GET", "/health"), ("GET", "/unsubscribe")})
# Inbound webhooks carry their own secret in the path instead of the API token (M51).
HOOK_PREFIXES = ("/hooks/engagers/",)


class TokenNotConfigured(RuntimeError):
    """API_TOKEN is missing or too short outside local dev with fake providers."""


def configured_token() -> str:
    return os.environ.get("API_TOKEN", "").strip()


def token_optional() -> bool:
    """Only local dev on fake providers may run without a token."""
    return runtime.environment() == "dev" and runtime.fake_providers()


def check_token_config() -> None:
    """Called at startup: refuse to serve without a strong token, except dev with fakes."""
    token = configured_token()
    if token_optional() and not token:
        return
    if len(token) < MIN_TOKEN_LENGTH:
        raise TokenNotConfigured(
            f"API_TOKEN must be set and at least {MIN_TOKEN_LENGTH} characters long"
        )


def tokens_match(given: str, expected: str) -> bool:
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


async def require_token(request: Request) -> None:
    if (request.method, request.url.path) in EXEMPT:
        return
    if request.method == "POST" and request.url.path.startswith(HOOK_PREFIXES):
        return
    expected = configured_token()
    if not expected and token_optional():
        return
    header = request.headers.get("authorization", "")
    scheme, _, given = header.partition(" ")
    if not expected or scheme.lower() != "bearer" or not tokens_match(given.strip(), expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid API token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # M39: only after the token checks out, confirm the requested workspace exists.
    import tenancy

    if request.headers.get(tenancy.HEADER) and not tenancy.workspace_exists(tenancy.current()):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No such workspace")
