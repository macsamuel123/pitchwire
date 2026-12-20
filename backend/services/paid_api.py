"""The only path to job boards, enrichment providers and other external HTTP APIs.

Every call goes through ``request`` (directly, or through the ``client`` context manager that
existing code uses in place of ``httpx.AsyncClient``). Before the call, the budget guard
enforces the per-run search and enrichment caps and the daily paid-API cap, and writes one
``api_usage`` row. With FAKE_PROVIDERS=true the call is answered by ``backend/fakes/http.py``.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx

import runtime
from fakes.http import FakeHttpClient
from services import budget, providers

logger = logging.getLogger(__name__)

SEARCH = budget.SEARCH_FEATURE
ENRICH = budget.ENRICH_FEATURE
PUBLISH = budget.PUBLISH_FEATURE
MEDIA = budget.MEDIA_FEATURE

# For callers that must tell a timeout from other network errors without importing httpx.
TimeoutError_ = httpx.TimeoutException
NetworkError = httpx.HTTPError


class GuardedClient:
    """A minimal ``httpx.AsyncClient`` look-alike: every request is capped and recorded."""

    def __init__(
        self, provider: str, feature: str, transport: httpx.AsyncClient | FakeHttpClient
    ) -> None:
        self.provider = provider
        self.feature = feature
        self._transport = transport

    async def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        if self.feature == ENRICH:  # contact and company data: only to allowed providers
            providers.ensure_allowed(self.provider, "enrichment")
        if self.feature == PUBLISH:  # approved content going out (M28)
            providers.ensure_allowed(self.provider, "publishing")
        if self.feature == MEDIA:  # approved text turned into audio (M29)
            providers.ensure_allowed(self.provider, "media")
        budget.check_and_record_api_call(self.provider, self.feature)
        return await self._transport.request(method, url, **kwargs)

    async def get(self, url: str, **kwargs: Any) -> httpx.Response:
        return await self.request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs: Any) -> httpx.Response:
        return await self.request("POST", url, **kwargs)


@asynccontextmanager
async def client(
    provider: str, feature: str, **client_options: Any
) -> AsyncIterator[GuardedClient]:
    """Use instead of ``httpx.AsyncClient(**client_options)`` for one provider and feature."""
    if runtime.fake_providers():
        yield GuardedClient(provider, feature, FakeHttpClient(provider))
        return
    async with httpx.AsyncClient(**client_options) as http:
        yield GuardedClient(provider, feature, http)


async def request(
    provider: str, feature: str, method: str, url: str, **kwargs: Any
) -> httpx.Response:
    """One capped, recorded HTTP call; enrichment providers must be on the allow-list.

    ``kwargs`` are httpx request options plus ``timeout``, ``headers`` and ``follow_redirects``,
    which configure the underlying client."""
    client_options = {
        key: kwargs.pop(key) for key in ("timeout", "follow_redirects") if key in kwargs
    }
    if feature == ENRICH:
        providers.ensure_allowed(provider, "enrichment")
    if feature == PUBLISH:
        providers.ensure_allowed(provider, "publishing")
    if feature == MEDIA:
        providers.ensure_allowed(provider, "media")
    async with client(provider, feature, **client_options) as guarded:
        return await guarded.request(method, url, **kwargs)
