"""Runtime settings: which environment this is, and whether fake providers are in use."""

from __future__ import annotations

import os


class FakeProvidersInProd(RuntimeError):
    """FAKE_PROVIDERS=true is refused when ENVIRONMENT=prod."""


def environment() -> str:
    return os.environ.get("ENVIRONMENT", "dev").strip().lower() or "dev"


def fake_providers() -> bool:
    """True when FAKE_PROVIDERS=true: LLM, paid APIs and SMTP use backend/fakes/."""
    return os.environ.get("FAKE_PROVIDERS", "false").strip().lower() == "true"


def check_startup() -> None:
    """Fail fast on settings that must never reach production."""
    if fake_providers() and environment() == "prod":
        raise FakeProvidersInProd("FAKE_PROVIDERS=true is not allowed when ENVIRONMENT=prod")
