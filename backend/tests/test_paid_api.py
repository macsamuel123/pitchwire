"""M2-C10: every job-board and enrichment call is counted and capped."""

from __future__ import annotations

import ast
import asyncio
from pathlib import Path

import httpx
import pytest
import respx
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

import models
from consultancy.schema import SearchRegion
from services import budget, contact_finder, job_searcher, paid_api

_REGION = SearchRegion(country="CA", location="Vancouver")

BACKEND_DIR = Path(__file__).resolve().parents[1]
ALLOWED = {Path("services/paid_api.py"), Path("services/alerts.py")}


def _uses_httpx(path: Path) -> bool:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(
            a.name.split(".")[0] == "httpx" for a in node.names
        ):
            return True
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "httpx":
            return True
        if isinstance(node, ast.Name) and node.id == "httpx":
            return True
    return False


def test_only_paid_api_and_alerts_use_httpx_M2_C10() -> None:
    files = [*BACKEND_DIR.glob("services/*.py"), *BACKEND_DIR.glob("routers/*.py")]
    offenders = [
        str(path.relative_to(BACKEND_DIR))
        for path in files
        if path.relative_to(BACKEND_DIR) not in ALLOWED and _uses_httpx(path)
    ]
    assert offenders == []


def test_job_search_calls_are_recorded_M2_C10(
    db_engine: Engine, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "test-id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test-key")
    with budget.run_scope("api:test") as run:
        jobs = asyncio.run(job_searcher._fetch_adzuna("analyst", _REGION))
    rows = db.execute(select(models.ApiUsage)).scalars().all()
    assert [(r.run_id, r.provider, r.feature) for r in rows] == [
        (run.run_id, "adzuna", "job_search")
    ]
    assert jobs[0]["company"] == "Northwind Freight Example"


@respx.mock
def test_search_call_after_the_cap_raises_M2_C10(
    db_engine: Engine, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.setenv("MAX_SEARCH_CALLS_PER_RUN", "2")
    monkeypatch.setenv("ADZUNA_APP_ID", "test-id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test-key")
    route = respx.get(url__startswith="https://api.adzuna.com/").mock(
        return_value=httpx.Response(200, json={"results": []})
    )
    with pytest.raises(budget.BudgetExceeded) as raised:
        with budget.run_scope("cron:job_search"):
            for _ in range(3):
                asyncio.run(job_searcher._fetch_adzuna("analyst", _REGION))
    assert raised.value.cap == budget.CAP_SEARCH_CALLS
    assert route.call_count == 2
    assert len(db.execute(select(models.ApiUsage)).scalars().all()) == 2


@respx.mock
def test_enrich_call_after_the_cap_raises_M2_C10(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.setenv("MAX_ENRICH_CALLS_PER_RUN", "1")
    _allow_all_enrichment(monkeypatch)
    monkeypatch.setenv("SERPAPI_KEY", "test-key")
    route = respx.get(url__startswith="https://serpapi.com/").mock(
        return_value=httpx.Response(200, json={"organic_results": []})
    )
    with pytest.raises(budget.BudgetExceeded) as raised:
        with budget.run_scope("api:contacts_enrich"):
            asyncio.run(contact_finder.enrich_from_serpapi("Northwind Freight Example"))
            asyncio.run(contact_finder.enrich_from_serpapi("Northwind Freight Example"))
    assert raised.value.cap == budget.CAP_ENRICH_CALLS
    assert route.call_count == 1


def test_daily_paid_cap_skips_free_providers_M2_C10(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    _allow_all_enrichment(monkeypatch)
    monkeypatch.setenv("MAX_PAID_API_CALLS_PER_DAY", "1")
    with budget.run_scope("api:test"):
        asyncio.run(paid_api.request("duckduckgo", "enrich", "GET", "https://duckduckgo.example/"))
        asyncio.run(paid_api.request("apollo", "enrich", "POST", "https://apollo.example/"))
        with pytest.raises(budget.BudgetExceeded) as raised:
            asyncio.run(paid_api.request("hunter", "enrich", "GET", "https://hunter.example/"))
    assert raised.value.cap == budget.CAP_PAID_API_DAY


def _allow_all_enrichment(monkeypatch: pytest.MonkeyPatch) -> None:
    """These cap tests use keyless sources the demo config doesn't allow (M16 allow-list)."""
    from services import providers

    monkeypatch.setattr(providers, "is_allowed", lambda provider, kind: True)


def test_paid_call_outside_run_scope_is_refused(db_engine: Engine) -> None:
    with pytest.raises(budget.NoRunScope):
        asyncio.run(paid_api.request("apollo", "enrich", "GET", "https://apollo.example/"))
