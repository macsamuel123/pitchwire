"""M12: search signals, sources and the noise gate come from config."""

from __future__ import annotations

import ast
import asyncio
import itertools
import logging
import re
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

import httpx
import pytest
import respx
import yaml
from conftest import DEMO_CONFIG, FIXTURE_CONFIGS, REPO_ROOT
from fastapi import BackgroundTasks
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from consultancy import loader
from fakes.llm import fake_llm
from services import budget, job_searcher, noise_gate, signal_detector
from services.sources import SOURCES

BACKEND = REPO_ROOT / "backend"
HOSTS = {
    "adzuna": "https://api.adzuna.com/",
    "theirstack": "https://api.theirstack.com/",
    "serpapi": "https://serpapi.com/",
    "jsearch": "https://jsearch.p.rapidapi.com/",
}


# ── helpers ───────────────────────────────────────────────────────────────────


@pytest.fixture
def signals_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., Any]]:
    """Copy the demo config, apply changes to signals.yaml, and make it the active config."""

    def use(**changes: Any):  # type: ignore[no-untyped-def]
        folder = tmp_path / "config"
        if folder.exists():
            shutil.rmtree(folder)
        shutil.copytree(DEMO_CONFIG, folder)
        path = folder / "signals.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        for dotted, value in changes.items():
            target = data
            *parents, last = dotted.split("__")
            for key in parents:
                target = target.setdefault(key, {})
            target[last] = value
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
        monkeypatch.setenv("CONSULTANCY_CONFIG", str(folder))
        loader.reset_cache()
        return loader.get_config()

    yield use
    loader.reset_cache()


@pytest.fixture
def no_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    for source in SOURCES:
        for name in source.env_keys:
            monkeypatch.delenv(name, raising=False)


def _configure(monkeypatch: pytest.MonkeyPatch, *keys: str) -> None:
    for source in SOURCES:
        if source.key in keys:
            for name in source.env_keys:
                monkeypatch.setenv(name, f"test-{name.lower()}")


def _job(**fields: Any) -> dict[str, Any]:
    job = {
        "company": "Riverbend Foods Distribution",
        "title": "Supply Chain Analyst",
        "url": "https://jobs.example/riverbend/1",
        "description": "Own our warehouse and inventory reporting across 3PL partners.",
        "date_posted": datetime.now(timezone.utc).isoformat(),
        "company_domain": "riverbend.example",
        "tech_stack": [],
        "hiring_name": "",
        "source": "adzuna",
    }
    job.update(fields)
    return job


def _process(db: Session, *jobs: dict[str, Any]) -> list[str]:
    signals = loader.get_config().signals
    with budget.run_scope("api:test_search") as run:
        ctx = job_searcher.SearchContext(
            signals=signals,
            cutoff=datetime.now(timezone.utc) - timedelta(days=signals.search.max_age_days),
            run_id=run.run_id,
        )
        return [job_searcher.process_job(db, job, ctx) for job in jobs]


def _run_cycle(keywords: str | None = None) -> dict[str, Any]:
    with budget.run_scope("cron:job_search"):
        return asyncio.run(job_searcher.run_search_cycle(keywords=keywords))


def _adzuna_posting(n: int, title: str = "Supply Chain Analyst") -> dict[str, Any]:
    return {
        "company": {"display_name": f"Example Wholesale {n}"},
        "title": title,
        "redirect_url": f"https://jobs.example/postings/{n}",
        "description": "Warehouse and inventory reporting for our distribution network.",
        "created": datetime.now(timezone.utc).isoformat(),
    }


def _mock_all_sources(postings: list[dict[str, Any]] | None = None) -> dict[str, respx.Route]:
    return {
        "adzuna": respx.get(url__startswith=HOSTS["adzuna"]).mock(
            return_value=httpx.Response(200, json={"results": postings or []})
        ),
        "theirstack": respx.post(url__startswith=HOSTS["theirstack"]).mock(
            return_value=httpx.Response(200, json={"data": []})
        ),
        "serpapi": respx.get(url__startswith=HOSTS["serpapi"]).mock(
            return_value=httpx.Response(200, json={"jobs_results": []})
        ),
        "jsearch": respx.get(url__startswith=HOSTS["jsearch"]).mock(
            return_value=httpx.Response(200, json={"data": []})
        ),
    }


# ── M12-C1: signal_category is a config string ────────────────────────────────


def test_no_signal_enum_in_backend_M12_C1(config) -> None:  # type: ignore[no-untyped-def]
    keys = {c.key for c in config.signals.categories}
    keys |= {"FABRIC_TRANSITION", "IOT_EDGE", "GOVERNANCE_GAP"}  # the removed legacy members
    for path in BACKEND.rglob("*.py"):
        if {".venv", "tests", "alembic"} & set(path.parts):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and any("Enum" in ast.unparse(b) for b in node.bases):
                body = ast.unparse(node)
                assert not any(k in body for k in keys), (path, node.name)


def test_no_ts_union_of_signal_keys_M12_C1(config) -> None:  # type: ignore[no-untyped-def]
    keys = {c.key for c in config.signals.categories}
    types_ts = (REPO_ROOT / "frontend/lib/types.ts").read_text(encoding="utf-8")
    for union in re.findall(r"=\s*((?:\s*\|?\s*['\"][^'\"]+['\"])+)", types_ts):
        assert not any(k in union for k in keys), union


def test_unknown_signal_values_are_kept_as_stored_M12_C1(client: TestClient, db: Session) -> None:
    lead = models.Lead(
        company_name="Legacy Co", job_title="Analyst", status="DRAFT", signal_category="OLD_KEY"
    )
    db.add(lead)
    db.commit()
    assert client.get(f"/leads/{lead.id}").json()["signal_category"] == "OLD_KEY"


# ── M12-C2: classify from config ──────────────────────────────────────────────


def test_classify_picks_the_category_with_most_hits_M12_C2(config) -> None:  # type: ignore[no-untyped-def]
    text = "We need safety stock and replenishment rules, plus a WMS rollout."
    assert signal_detector.classify(text) == "INVENTORY_OPTIMIZATION"
    assert signal_detector.classify("Nothing relevant here") == config.signals.fallback_category


def test_classify_differs_between_configs_M12_C2(config_override) -> None:  # type: ignore[no-untyped-def]
    text = "Legal operations team adopting CLM for contract management and safety stock."
    demo = signal_detector.classify(text)
    acme = config_override("acme_legal_ops")
    assert signal_detector.classify(text) == "CONTRACT_BACKLOG"
    assert demo != "CONTRACT_BACKLOG"
    assert demo in {"INVENTORY_OPTIMIZATION", "GENERAL_OPERATIONS"}
    assert acme.signals.fallback_category == "LEGAL_OPS_GENERAL"


def test_keywords_match_whole_words_M12_C2() -> None:
    assert signal_detector.classify("We ship items daily") != "TRANSPORT_VISIBILITY"
    assert signal_detector.classify("Our TMS and freight team") == "TRANSPORT_VISIBILITY"


# ── M12-C3: queries from config, overrides take precedence ────────────────────


@respx.mock
def test_queries_come_from_job_titles_and_regions_M12_C3(
    db: Session, monkeypatch: pytest.MonkeyPatch, no_sources: None, config
) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    _configure(monkeypatch, "adzuna", "theirstack")
    routes = _mock_all_sources()
    _run_cycle()
    signals = config.signals
    asked = {
        (
            dict(c.request.url.params)["what"],
            dict(c.request.url.params)["where"],
            c.request.url.path.split("/")[4],
        )
        for c in routes["adzuna"].calls
    }
    expected = {
        (title, region.location, region.country.lower())
        for title in signals.job_titles
        for region in signals.search.regions
    }
    assert asked == expected
    body = routes["theirstack"].calls[0].request.content.decode()
    for value in [*signals.job_titles, "sql", *signals.keywords]:
        assert value in body
    assert '"CA"' in body and '"US"' in body


def test_no_hard_coded_search_defaults_M12_C3() -> None:
    source = (BACKEND / "services/job_searcher.py").read_text(encoding="utf-8")
    assert "search_queries.json" not in source
    assert not (BACKEND / "search_queries.json").exists()
    for literal in ('"Canada"', '"ca"', '["CA"]'):
        assert literal not in source


@respx.mock
def test_overrides_take_precedence_over_config_M12_C3(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch, no_sources: None, config
) -> None:  # type: ignore[no-untyped-def]
    assert client.get("/scraper/queries").json() == {
        "queries": list(config.signals.job_titles),
        "source": "config",
    }
    response = client.put("/scraper/queries", json={"queries": ["Fleet Analyst", " "]})
    assert response.json() == {"queries": ["Fleet Analyst"], "source": "override"}
    assert db.execute(select(models.SearchQueryOverride.query)).scalars().all() == ["Fleet Analyst"]

    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    _configure(monkeypatch, "adzuna")
    routes = _mock_all_sources()
    _run_cycle()
    assert {dict(c.request.url.params)["what"] for c in routes["adzuna"].calls} == {"Fleet Analyst"}

    assert client.put("/scraper/queries", json={"queries": []}).json()["source"] == "config"


def test_bad_query_payload_is_422_M12_C3(client: TestClient) -> None:
    assert client.put("/scraper/queries", json={"queries": "nope"}).status_code == 422


# ── M12-C4: a source runs only with its keys ──────────────────────────────────


@respx.mock
@pytest.mark.parametrize(
    "configured",
    [set(c) for n in range(5) for c in itertools.combinations(sorted(HOSTS), n)],
    ids=lambda c: "+".join(sorted(c)) or "none",
)
def test_only_configured_sources_run_M12_C4(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    no_sources: None,
    configured: set[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    _configure(monkeypatch, *configured)
    routes = _mock_all_sources()
    with caplog.at_level(logging.INFO, logger="services.job_searcher"):
        summary = _run_cycle()
    assert {key for key, route in routes.items() if route.called} == configured
    assert set(summary["sources_run"]) == configured
    skipped_lines = [
        r.getMessage() for r in caplog.records if "skipped: missing keys" in r.getMessage()
    ]
    assert len(skipped_lines) == 4 - len(configured)
    for key in set(HOSTS) - configured:
        assert sum(key in line for line in skipped_lines) == 1
    if not configured:
        assert summary["counts"]["created"] == 0
        assert summary["warnings"] == [job_searcher.NO_SOURCE_WARNING]


def test_status_reports_each_source_M12_C4(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, no_sources: None
) -> None:
    _configure(monkeypatch, "jsearch")
    monkeypatch.setenv("ADZUNA_APP_ID", "only-half")
    status = {s["key"]: s["status"] for s in client.get("/scraper/status").json()["sources"]}
    assert status == {
        "adzuna": "missing_keys",
        "theirstack": "missing_keys",
        "serpapi": "missing_keys",
        "jsearch": "configured",
    }


# ── M12-C5: relevance from config ─────────────────────────────────────────────


def test_title_match_is_relevant_M12_C5() -> None:
    assert job_searcher.is_relevant("Senior Supply Chain Data Analyst", "")


def test_description_only_match_is_relevant_M12_C5(config) -> None:  # type: ignore[no-untyped-def]
    assert config.signals.relevance.min_description_matches == 2
    assert job_searcher.is_relevant("Planner", "Run our warehouse and inventory systems.")


def test_unrelated_posting_is_rejected_M12_C5(db: Session) -> None:
    assert not job_searcher.is_relevant("Planner", "Only the warehouse is mentioned.")
    assert _process(db, _job(title="Pastry Chef", description="Croissants daily.")) == [
        "irrelevant"
    ]


def test_min_description_matches_comes_from_config_M12_C5(signals_config) -> None:  # type: ignore[no-untyped-def]
    signals_config(relevance={"min_description_matches": 1})
    assert job_searcher.is_relevant("Planner", "Only the warehouse is mentioned.")


# ── M63-C1: require_title_and_keywords (off-niche employers with a matching title) ────────────


def test_require_title_and_keywords_drops_title_only_match_M63_C1(signals_config) -> None:  # type: ignore[no-untyped-def]
    """With the flag on, a configured title at an off-niche employer (no keyword) is dropped."""
    signals_config(
        keywords=["seed", "series a", "early-stage"],
        relevance={"min_description_matches": 1, "require_title_and_keywords": True},
    )
    # Default behaviour would keep this on the title alone; the flag requires a keyword too.
    assert not job_searcher.is_relevant(
        "Supply Chain Data Analyst", "Join our national supermarket chain."
    )


def test_require_title_and_keywords_keeps_title_plus_keyword_M63_C1(signals_config) -> None:  # type: ignore[no-untyped-def]
    signals_config(
        keywords=["seed", "series a", "early-stage"],
        relevance={"min_description_matches": 1, "require_title_and_keywords": True},
    )
    assert job_searcher.is_relevant(
        "Supply Chain Data Analyst", "Series A startup scaling our logistics team."
    )


def test_require_title_and_keywords_still_needs_a_title_M63_C1(signals_config) -> None:  # type: ignore[no-untyped-def]
    """Keywords alone no longer pass when the flag is on: the role must match too."""
    signals_config(
        keywords=["seed", "series a", "early-stage"],
        relevance={"min_description_matches": 1, "require_title_and_keywords": True},
    )
    assert not job_searcher.is_relevant("Pastry Chef", "Series A startup, seed funding closed.")


def test_require_title_and_keywords_defaults_off_M63_C1() -> None:
    """Default config is unchanged: a title match alone is still relevant."""
    assert job_searcher.is_relevant("Senior Supply Chain Data Analyst", "")


# ── M12-C6: excluded companies and competitors ────────────────────────────────


@pytest.mark.parametrize(
    ("company", "code"),
    [
        ("Harborline Analytics Inc.", "excluded_company"),
        ("Example Logistics Consulting", "competitor"),
    ],
)
def test_excluded_and_competitors_never_become_leads_M12_C6(
    client: TestClient, db: Session, company: str, code: str
) -> None:
    assert _process(db, _job(company=company)) == ["excluded"]
    assert db.execute(select(models.Lead)).first() is None
    log = client.get("/noise-gate/log").json()
    assert [(row["company_name"], row["reason_code"]) for row in log] == [(company, code)]
    assert log[0]["reason"]


# ── M12-C7: regex layer from config and the blacklist ─────────────────────────


@pytest.mark.parametrize(
    ("job", "reason"),
    [
        (
            _job(company="Example Staffing Group"),
            "Matched staffing agency: 'Example Staffing Group'",
        ),
        (
            _job(description="We are hiring on behalf of our client, a warehouse operator."),
            "Matched recruiter term: 'our client'",
        ),
        (
            _job(company_domain="bluestaffing.example"),
            "Matched domain pattern: '*staffing*'",
        ),
    ],
)
def test_regex_layer_reasons_M12_C7(job: dict[str, Any], reason: str) -> None:
    posting = noise_gate.Posting(
        company=job["company"],
        title=job["title"],
        description=job["description"],
        url=job["url"],
        domain=job["company_domain"],
    )
    decision = noise_gate.regex_filter(None, posting)
    assert decision.gated
    assert decision.reason == reason


def test_blacklist_table_is_checked_M12_C7(db: Session) -> None:
    db.add(models.Blacklist(name="Riverbend Foods", type="company", added_at=datetime.now()))
    db.commit()
    assert _process(db, _job()) == ["gated"]
    row = db.execute(select(models.NoiseGateLog)).scalar_one()
    assert row.reason == "Matched blacklist company: 'Riverbend Foods'"


def test_clean_posting_passes_the_regex_layer_M12_C7() -> None:
    job = _job()
    posting = noise_gate.Posting(job["company"], job["title"], job["description"], job["url"])
    assert not noise_gate.regex_filter(None, posting).gated


def test_noise_gate_module_has_no_term_lists_M12_C7() -> None:
    tree = ast.parse((BACKEND / "services/noise_gate.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            strings = [
                e for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)
            ]
            assert len(strings) <= 3, ast.unparse(node)


# ── M12-C8: the LLM layer ─────────────────────────────────────────────────────


def test_llm_layer_passes_a_confident_reply_M12_C8(db: Session) -> None:
    assert _process(db, _job()) == ["created"]
    assert [c["feature"] for c in fake_llm.calls].count("noise_gate") == 1


@pytest.mark.parametrize(
    "reply",
    ['{"confidence": 0.2, "reason": "Reads like an agency"}', "not json", '{"confidence": "high"}'],
)
def test_low_confidence_or_malformed_is_gated_M12_C8(db: Session, reply: str) -> None:
    fake_llm.overrides["noise_gate"] = reply
    assert _process(db, _job()) == ["gated"]
    row = db.execute(select(models.NoiseGateLog)).scalar_one()
    assert row.reason_code == "llm_low_confidence"
    assert db.execute(select(models.Lead)).first() is None


def test_llm_layer_off_makes_no_call_M12_C8(db: Session, signals_config) -> None:  # type: ignore[no-untyped-def]
    signals_config(noise_gate__llm_layer={"enabled": False, "min_confidence": 0.7})
    assert _process(db, _job()) == ["created"]
    assert "noise_gate" not in [c["feature"] for c in fake_llm.calls]


def test_postings_gated_by_regex_never_reach_the_llm_M12_C8(db: Session) -> None:
    _process(db, _job(company="Example Talent Partners"))
    assert "noise_gate" not in [c["feature"] for c in fake_llm.calls]


# ── M12-C9: deduplication ─────────────────────────────────────────────────────


def test_reingesting_a_posting_creates_no_new_lead_M12_C9(db: Session) -> None:
    first = _job()
    again = _job(company="Riverbend Foods Distribution, Inc.", url=first["url"] + "/?utm_source=x")
    assert _process(db, first) == ["created"]
    assert _process(db, again, first) == ["duplicate", "duplicate"]
    assert len(db.execute(select(models.Lead)).scalars().all()) == 1


def test_same_company_other_posting_is_a_new_lead_M12_C9(db: Session) -> None:
    other = _job(url="https://jobs.example/riverbend/2", title="Inventory Planner")
    assert _process(db, _job(), other) == ["created", "created"]


def test_the_same_job_under_another_link_is_a_duplicate_M59_C1(db: Session) -> None:
    """Found on the first live search: one job listed twice by the board (two links)."""
    again = _job(
        url="https://jobs.example/riverbend/2",
        company="Riverbend Foods Distribution Inc.",
        title="  supply chain   ANALYST ",
    )
    assert _process(db, _job(), again) == ["created", "duplicate"]
    assert len(db.execute(select(models.Lead)).scalars().all()) == 1


def test_the_same_job_in_a_later_run_is_a_duplicate_even_after_a_reject_M59_C2(
    db: Session,
) -> None:
    assert _process(db, _job()) == ["created"]
    lead = db.execute(select(models.Lead)).scalars().one()
    lead.status = models.LeadStatus.REJECTED
    db.commit()
    assert _process(db, _job(url="https://jobs.example/riverbend/9")) == ["duplicate"]


def test_the_same_job_after_the_window_is_a_new_lead_M59_C2(db: Session) -> None:
    assert _process(db, _job()) == ["created"]
    lead = db.execute(select(models.Lead)).scalars().one()
    lead.created_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(
        days=job_searcher.SAME_POSTING_DAYS + 1
    )
    db.commit()
    assert _process(db, _job(url="https://jobs.example/riverbend/9")) == ["created"]


def test_unique_index_rejects_a_duplicate_key_M12_C9(db: Session) -> None:
    from sqlalchemy.exc import IntegrityError

    for _ in range(2):
        db.add(models.Lead(company_name="A", job_title="B", status="DRAFT", dedupe_key="a|u"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_manual_duplicate_is_409_M12_C9(client: TestClient) -> None:
    body = {
        "company_name": "Riverbend Foods",
        "job_title": "Analyst",
        "job_url": "https://jobs.example/riverbend/9",
    }
    assert client.post("/leads/", json=body).status_code == 201
    assert client.post("/leads/", json=body).status_code == 409


# ── M12-C10: background runs ──────────────────────────────────────────────────


def test_run_returns_an_id_without_searching_M12_C10(db: Session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from routers import scraper

    started = time.perf_counter()
    background = BackgroundTasks()
    result = scraper.run_search(background, keywords=None)
    assert time.perf_counter() - started < 1
    assert len(background.tasks) == 1
    run = db.get(models.Run, result["run_id"])
    assert run is not None
    assert (run.name, run.status) == ("api:scraper_run", "queued")


def test_run_completes_with_counts_M12_C10(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, no_sources: None
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "true")
    _configure(monkeypatch, "adzuna")
    response = client.post("/scraper/run", json={})
    assert response.status_code == 202
    run_id = response.json()["run_id"]
    run = client.get(f"/scraper/runs/{run_id}").json()
    assert run["status"] == "completed"
    assert run["name"] == "api:scraper_run"
    assert run["counts"]["created"] == 1  # the fake posting, deduplicated across queries
    assert run["counts"]["duplicate"] > 0
    assert run["sources_run"] == ["adzuna"]


@respx.mock
def test_run_stops_at_the_search_call_cap_M12_C10(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, no_sources: None, signals_config
) -> None:  # type: ignore[no-untyped-def]
    # Real providers are off-limits in tests, so the LLM layer (which would call one) is off.
    signals_config(noise_gate__llm_layer={"enabled": False, "min_confidence": 0.7})
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.setenv("MAX_SEARCH_CALLS_PER_RUN", "2")
    _configure(monkeypatch, "adzuna")
    routes = _mock_all_sources([_adzuna_posting(1)])
    run_id = client.post("/scraper/run", json={}).json()["run_id"]
    run = client.get(f"/scraper/runs/{run_id}").json()
    assert run["status"] == "budget_exceeded"
    assert routes["adzuna"].call_count == 2
    assert run["counts"]["created"] == 1, "postings fetched before the cap are kept"


def test_unknown_run_is_404_M12_C10(client: TestClient) -> None:
    assert client.get("/scraper/runs/999").status_code == 404


def test_keywords_replace_queries_for_one_run_M12_C10(
    db: Session, monkeypatch: pytest.MonkeyPatch, no_sources: None
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "true")
    _configure(monkeypatch, "adzuna")
    from fakes.http import fake_calls

    _run_cycle(keywords="Fleet Analyst")
    adzuna = [c for c in fake_calls if c["provider"] == "adzuna"]
    assert len(adzuna) == len(loader.get_config().signals.search.regions)


def test_fixture_configs_folder_exists() -> None:
    assert (FIXTURE_CONFIGS / "acme_legal_ops" / "signals.yaml").exists()
