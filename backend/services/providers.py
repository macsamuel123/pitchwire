"""The provider allow-list (INV-11, M16).

Contact and company data may go only to the providers that ``compliance.yaml`` lists under
``allowed_providers`` for their kind:

- ``llm``: the model providers (``anthropic`` for completions, ``openai`` for embeddings);
- ``enrichment``: contact enrichment (Apollo, Hunter and any other enrich-feature HTTP call);
- ``observability``: tracing (Langfuse receives prompts);
- ``publishing``: where approved content goes out (``postgres`` for a site's own database,
  ``ayrshare`` for social posts);
- ``media``: services that turn approved text into audio (``elevenlabs``, M29).

``ensure_allowed`` runs before any network I/O in ``llm.py``, in ``paid_api.py`` for enrichment
calls, and before the Langfuse client is built. A refused provider raises ``ProviderNotAllowed``
and is logged at ERROR; nothing is sent.
"""

from __future__ import annotations

import logging
from typing import Literal

from consultancy.loader import get_config

logger = logging.getLogger(__name__)

Kind = Literal["llm", "enrichment", "observability", "publishing", "media"]
KINDS: tuple[Kind, ...] = ("llm", "enrichment", "observability", "publishing", "media")


class ProviderNotAllowed(Exception):
    """A provider isn't listed in compliance.yaml allowed_providers for this kind of data."""

    def __init__(self, provider: str, kind: str) -> None:
        self.provider = provider
        self.kind = kind
        super().__init__(
            f"{provider!r} is not an allowed {kind} provider "
            f"(allowed_providers.{kind} in the compliance config)"
        )


def allowed(kind: Kind) -> list[str]:
    return list(getattr(get_config().compliance.allowed_providers, kind))


def is_allowed(provider: str, kind: Kind) -> bool:
    return provider.lower() in {p.lower() for p in allowed(kind)}


def ensure_allowed(provider: str, kind: Kind, *, quiet: bool = False) -> None:
    """Raise ProviderNotAllowed unless ``provider`` is listed for ``kind``.

    Logs at ERROR, except with ``quiet=True`` for optional providers (tracing), whose absence
    is reported once at startup instead.
    """
    if kind not in KINDS:
        raise ValueError(f"unknown provider kind {kind!r}")
    if is_allowed(provider, kind):
        return
    error = ProviderNotAllowed(provider, kind)
    if not quiet:
        logger.error("Refused: %s", error)
    raise error
