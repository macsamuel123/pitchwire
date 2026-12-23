"""M16: the provider allow-list for LLM, enrichment and observability."""

from __future__ import annotations

import ast
import asyncio
import logging
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from conftest import REPO_ROOT
from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from consultancy import loader
from services import budget, llm, paid_api, providers

BACKEND = REPO_ROOT / "backend"


@pytest.fixture
def allow(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    """Replace allowed_providers in the active config for one test."""

    def set_allowed(**kinds: list[str]) -> None:
        config = loader.get_config()
        allowed = config.compliance.allowed_providers.model_copy(update=kinds)
        compliance = config.compliance.model_copy(update={"allowed_providers": allowed})
        patched = replace(config, compliance=compliance)
        monkeypatch.setattr(loader, "_cached", {1: patched})

    yield set_allowed
    loader.reset_cache()


# ── M16-C1: ensure_allowed before any network I/O ─────────────────────────────


def test_ensure_allowed_raises_and_logs_M16_C1(caplog: pytest.LogCaptureFixture, allow) -> None:  # type: ignore[no-untyped-def]
    allow(llm=["anthropic"])
    providers.ensure_allowed("anthropic", "llm")
    with caplog.at_level(logging.ERROR), pytest.raises(providers.ProviderNotAllowed):
        providers.ensure_allowed("openai", "llm")
    assert "openai" in caplog.text and caplog.records[-1].levelno == logging.ERROR


@respx.mock
def test_embed_refused_with_zero_requests_M16_C1(
    db: Session, monkeypatch: pytest.MonkeyPatch, allow
) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai")
    route = respx.route(host="api.openai.com").mock(return_value=httpx.Response(500))
    allow(llm=["anthropic"])
    with budget.run_scope("api:test"), pytest.raises(providers.ProviderNotAllowed):
        llm.embed("lead_embedding", "Warehouse analyst")
    assert route.call_count == 0
    assert db.execute(select(models.LlmUsage)).first() is None


def test_complete_refused_when_anthropic_is_not_listed_M16_C1(db: Session, allow) -> None:  # type: ignore[no-untyped-def]
    allow(llm=["openai"])
    with budget.run_scope("api:test"), pytest.raises(providers.ProviderNotAllowed):
        llm.complete("pitch", "Hello", max_tokens=10)


@respx.mock
def test_enrichment_refused_before_the_request_M16_C1(
    db: Session, monkeypatch: pytest.MonkeyPatch, allow
) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    route = respx.route(host="api.apollo.io").mock(return_value=httpx.Response(200, json={}))
    allow(enrichment=["hunter"])
    with budget.run_scope("api:test"), pytest.raises(providers.ProviderNotAllowed):
        asyncio.run(paid_api.request("apollo", "enrich", "POST", "https://api.apollo.io/v1/x"))
    assert route.call_count == 0
    assert db.execute(select(models.ApiUsage)).first() is None, "a refused call isn't counted"


@respx.mock
def test_job_boards_are_not_enrichment_M16_C1(
    db: Session, monkeypatch: pytest.MonkeyPatch, allow
) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    respx.get(url__startswith="https://api.adzuna.com/").mock(return_value=httpx.Response(200))
    allow(enrichment=[])
    with budget.run_scope("api:test"):
        asyncio.run(paid_api.request("adzuna", "search", "GET", "https://api.adzuna.com/x"))


def test_pipeline_marks_the_stage_failed_when_llm_is_refused_M16_C1(db: Session, allow) -> None:  # type: ignore[no-untyped-def]
    from services import pipeline

    lead = models.Lead(company_name="A", job_title="B", status=models.LeadStatus.DRAFT)
    db.add(lead)
    db.commit()
    allow(llm=[])
    with budget.run_scope("api:test"):
        status = asyncio.run(pipeline.run_stage(db, lead, "pitch"))
    assert status == "failed"
    stage = next(s for s in pipeline.stages(db, lead.id) if s["stage"] == "pitch")
    assert "not an allowed llm provider" in stage["error"]


def test_contact_stage_skipped_when_enrichment_is_refused_M16_C1(
    db: Session, monkeypatch: pytest.MonkeyPatch, allow
) -> None:  # type: ignore[no-untyped-def]
    from services import pipeline

    monkeypatch.setenv("APOLLO_API_KEY", "fake")
    lead = models.Lead(company_name="A", job_title="B", status=models.LeadStatus.DRAFT)
    db.add(lead)
    db.commit()
    allow(enrichment=[])
    with budget.run_scope("api:test"):
        assert asyncio.run(pipeline.run_stage(db, lead, "contact")) == "skipped"


def test_refusal_over_the_api_is_403_M16_C1(client, db: Session, allow) -> None:  # type: ignore[no-untyped-def]
    lead = models.Lead(company_name="A", job_title="B", status=models.LeadStatus.DRAFT)
    db.add(lead)
    db.commit()
    allow(llm=[])
    response = client.post(f"/media/leads/{lead.id}/generate-pitch", json={})
    assert response.status_code == 403
    assert "allowed llm provider" in response.json()["detail"]


# ── M16-C2: Langfuse only when allowed ────────────────────────────────────────


def test_no_langfuse_client_when_not_allowed_M16_C2(
    db: Session, monkeypatch: pytest.MonkeyPatch, allow, caplog: pytest.LogCaptureFixture
) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "test-secret")
    built: list[dict[str, Any]] = []
    captured: list[Any] = []

    class CountingLangfuse:
        def __init__(self, **options: Any) -> None:
            built.append(options)

        def start_generation(self, **payload: Any) -> None:
            captured.append(payload)

    monkeypatch.setattr(llm, "langfuse_factory", CountingLangfuse)
    llm.reset_langfuse_client()
    allow(observability=[])

    with caplog.at_level(logging.WARNING):
        llm.tracing_status()
    assert [r.levelno for r in caplog.records if "Tracing is off" in r.getMessage()] == [
        logging.WARNING
    ]

    with budget.run_scope("api:test"):
        text = llm.complete("pitch", "Hello", max_tokens=10)
    assert text
    assert built == [] and captured == []
    assert db.execute(select(models.LlmUsage)).scalars().first() is not None, "usage still recorded"
    llm.reset_langfuse_client()


def test_langfuse_client_is_built_when_allowed_M16_C2(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "test-secret")
    built: list[dict[str, Any]] = []

    class CountingLangfuse:
        def __init__(self, **options: Any) -> None:
            built.append(options)

        def start_generation(self, **payload: Any) -> None:
            return None

    monkeypatch.setattr(llm, "langfuse_factory", CountingLangfuse)
    llm.reset_langfuse_client()
    with budget.run_scope("api:test"):
        llm.complete("pitch", "Hello", max_tokens=10)
    assert len(built) == 1
    llm.reset_langfuse_client()


def test_caps_still_apply_without_tracing_M16_C2(
    db: Session, monkeypatch: pytest.MonkeyPatch, allow
) -> None:  # type: ignore[no-untyped-def]
    allow(observability=[])
    monkeypatch.setenv("MAX_COST_PER_RUN_USD", "0.000001")
    with budget.run_scope("api:test"), pytest.raises(budget.BudgetExceeded):
        llm.complete("pitch", "Hello", max_tokens=1000)


# ── M16-C3: embeddings off → tag overlap ──────────────────────────────────────


def test_seed_and_matching_fall_back_to_tags_M16_C3(client, db: Session, allow) -> None:  # type: ignore[no-untyped-def]
    from consultancy import seed

    allow(llm=["anthropic"])
    with budget.run_scope("cli:seed"):
        result = seed.seed(db)
    assert result.embedded == 0
    assert all(c.vector_embedding is None for c in db.execute(select(models.Capability)).scalars())

    response = client.post(
        "/leads/",
        json={
            "company_name": "Riverbend Foods",
            "job_title": "Warehouse Operations Analyst",
            "raw_jd": "Pick accuracy reports in the warehouse.",
            "tech_stack": ["WMS"],
        },
    )
    assert response.status_code == 201, response.text
    detail = client.get(f"/leads/{response.json()['id']}").json()
    assert detail["case_study_matches"], "matching still works, on tags"
    lead = db.get(models.Lead, response.json()["id"])
    assert lead is not None and lead.jd_embedding is None


# ── M16-C4: no outbound path skips the allow-list ─────────────────────────────


def _modules() -> list[Path]:
    paths = []
    for path in BACKEND.rglob("*.py"):
        rel = path.relative_to(BACKEND)
        # Tests and the in-process fakes never reach the network.
        if rel.parts[0] in {".venv", "tests", "fakes", "alembic"}:
            continue
        paths.append(path)
    return paths


def _imports(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_only_the_gateways_import_provider_sdks_and_httpx_M16_C4() -> None:
    allowed_importers = {
        "anthropic": {"services/llm.py"},
        "openai": {"services/llm.py"},
        "langfuse": {"services/llm.py"},
        "httpx": {"services/paid_api.py", "services/alerts.py"},
        "requests": set(),
        "aiohttp": set(),
        "urllib3": set(),
        # M22-C1: one IMAP reader, one SMTP sender
        "imaplib": {"services/inbox.py"},
        "smtplib": {"services/email_sender.py"},
    }
    for path in _modules():
        rel = str(path.relative_to(BACKEND))
        imported = _imports(ast.parse(path.read_text(encoding="utf-8")))
        for module, importers in allowed_importers.items():
            if module in imported:
                assert rel in importers, f"{rel} imports {module}"


def test_only_llm_constructs_a_langfuse_client_M16_C4() -> None:
    for path in _modules():
        rel = str(path.relative_to(BACKEND))
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and "Langfuse" in ast.unparse(node.func):
                assert rel == "services/llm.py", rel


def _calls_ensure_allowed(path: Path, function: str) -> bool:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function:
            return any(
                isinstance(n, ast.Call) and ast.unparse(n.func).endswith("ensure_allowed")
                for n in ast.walk(node)
            )
    raise AssertionError(f"{function} not found in {path.name}")


@pytest.mark.parametrize(
    ("module", "function"),
    [
        ("services/llm.py", "complete"),
        ("services/llm.py", "embed"),
        ("services/llm.py", "embed_batch"),
        ("services/llm.py", "_get_langfuse"),
        ("services/paid_api.py", "request"),
    ],
)
def test_guarded_functions_call_ensure_allowed_M16_C4(module: str, function: str) -> None:
    assert _calls_ensure_allowed(BACKEND / module, function)


def test_every_guarded_http_request_checks_the_allow_list_M16_C4() -> None:
    """GuardedClient.request is the one method every paid_api call goes through."""
    tree = ast.parse((BACKEND / "services/paid_api.py").read_text(encoding="utf-8"))
    guarded = next(
        n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == "GuardedClient"
    )
    method = next(
        n for n in guarded.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "request"
    )
    assert "ensure_allowed" in ast.unparse(method)
