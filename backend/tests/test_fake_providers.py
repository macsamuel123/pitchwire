"""M2-C12: FAKE_PROVIDERS=true routes LLM, paid APIs and SMTP to backend/fakes/."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

import runtime
from fakes.http import fake_calls
from fakes.llm import fake_embeddings, fake_llm
from fakes.smtp import fake_smtp
from services import budget, email_sender, llm, paid_api


def test_every_module_uses_its_fake_M2_C12(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "true")

    def _no_real_client(*_: object, **__: object) -> None:
        raise AssertionError("a real provider client was constructed")

    monkeypatch.setattr(llm, "_anthropic", _no_real_client)
    monkeypatch.setattr(llm, "_openai", _no_real_client)
    monkeypatch.setattr(paid_api.httpx, "AsyncClient", _no_real_client)
    monkeypatch.setattr(email_sender.smtplib, "SMTP_SSL", _no_real_client)

    with budget.run_scope("api:test"):
        assert llm.complete("pitch", "hello", max_tokens=10) == "Fake pitch response."
        assert len(llm.embed("lead_embedding", "hello")) == llm.EMBEDDING_DIMS
        response = asyncio.run(
            paid_api.request("adzuna", "job_search", "GET", "https://api.adzuna.example/")
        )
    ok, error = asyncio.run(email_sender.send_email("jane@client.example", "Hi", "Body"))

    assert len(fake_llm.calls) == 1
    assert len(fake_embeddings.calls) == 1
    assert fake_calls == [
        {"provider": "adzuna", "method": "GET", "url": "https://api.adzuna.example/"}
    ]
    assert response.json()["results"][0]["title"] == "Supply Chain Data Analyst"
    assert (ok, error) == (True, None)
    assert [m["to"] for m in fake_smtp.sent] == [["jane@client.example"]]


def test_fake_providers_refused_in_prod_M2_C12(monkeypatch: pytest.MonkeyPatch) -> None:
    import main

    monkeypatch.setenv("FAKE_PROVIDERS", "true")
    monkeypatch.setenv("ENVIRONMENT", "prod")
    with pytest.raises(runtime.FakeProvidersInProd):
        with TestClient(main.app):
            pass


def test_prod_without_fakes_starts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.setenv("ENVIRONMENT", "prod")
    runtime.check_startup()
