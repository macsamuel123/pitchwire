"""M8: the Graph/OneDrive deck path, video, Gamma, Instantly, SendGrid, Slack and extra job
sources are gone."""

from __future__ import annotations

import importlib.util
import subprocess
from datetime import datetime
from pathlib import Path

import pytest
from conftest import REPO_ROOT, downgrade, migrate
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.orm import Session

import models
from services import deck_generator, job_searcher
from services.sources import SOURCES

NOW = datetime(2026, 12, 13, 12, 0, 0)


# ── M8-C1 and the data policy of migration 005 ────────────────────────────────


def test_graph_deck_function_is_gone_M8_C1() -> None:
    assert not hasattr(deck_generator, "generate_graph_deck")


def _columns(engine: Engine, table: str) -> set[str]:
    return {c["name"] for c in inspect(engine).get_columns(table)}


def _seeded_roundtrip(url: str) -> None:
    """Seed rows at 004, upgrade to 005, check, downgrade to 004, check."""
    migrate(url, "004")
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO leads (id, company_name, job_title, source, created_at) "
                    "VALUES (1, 'Northwind Freight Example', 'Analyst', 'manual', :now)"
                ),
                {"now": NOW},
            )
            conn.execute(
                text(
                    "INSERT INTO video_assets (id, lead_id, status, created_at) "
                    "VALUES (1, 1, 'READY', :now)"
                ),
                {"now": NOW},
            )
            conn.execute(
                text(
                    "INSERT INTO pitch_decks (id, lead_id, provider, status, title, "
                    "onedrive_item_id, created_at) "
                    "VALUES (1, 1, 'claude', 'READY', 'Deck', 'item-1', :now)"
                ),
                {"now": NOW},
            )
            conn.execute(
                text(
                    "INSERT INTO outreach (id, lead_id, draft_text, outreach_status, "
                    "video_asset_id, deck_id, created_at) "
                    "VALUES (1, 1, 'Hello', 'PENDING', 1, 1, :now)"
                ),
                {"now": NOW},
            )

        migrate(url, "005")
        assert "video_assets" not in inspect(engine).get_table_names()
        assert "video_asset_id" not in _columns(engine, "outreach")
        assert "onedrive_item_id" not in _columns(engine, "pitch_decks")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT title FROM pitch_decks")).scalar_one() == "Deck"
            assert conn.execute(text("SELECT deck_id FROM outreach")).scalar_one() == 1

        downgrade(url, "004")
        assert "video_assets" in inspect(engine).get_table_names()
        assert "onedrive_item_id" in _columns(engine, "pitch_decks")
        assert "video_asset_id" in _columns(engine, "outreach")
        onedrive = next(
            c for c in inspect(engine).get_columns("pitch_decks") if c["name"] == "onedrive_item_id"
        )
        assert onedrive["nullable"] is True
        with engine.connect() as conn:
            assert conn.execute(text("SELECT COUNT(*) FROM video_assets")).scalar_one() == 0
            assert (
                conn.execute(text("SELECT onedrive_item_id FROM pitch_decks")).scalar_one() is None
            )
            assert conn.execute(text("SELECT video_asset_id FROM outreach")).scalar_one() is None
            assert conn.execute(text("SELECT title FROM pitch_decks")).scalar_one() == "Deck"
    finally:
        engine.dispose()


def test_migration_005_keeps_rows_both_ways_sqlite_M8_C1(tmp_path: Path) -> None:
    _seeded_roundtrip(f"sqlite:///{tmp_path / 'm8.db'}")


@pytest.mark.postgres
def test_migration_005_keeps_rows_both_ways_postgres_M8_C1(postgres: Engine) -> None:
    url = postgres.url.render_as_string(hide_password=False)
    downgrade(url)
    try:
        _seeded_roundtrip(url)
    finally:
        downgrade(url)
        migrate(url)


# ── M8-C2: video, Gamma and other providers are gone ──────────────────────────


def test_video_service_and_routes_are_gone_M8_C2() -> None:
    from main import app

    assert importlib.util.find_spec("services.video_generator") is None
    assert not hasattr(models, "VideoAsset")
    paths = [r.path for r in app.routes if isinstance(r, APIRoute)]
    # M29 (owner decision in PLAN.md) brings back one narrated video per approved blog post,
    # downloaded from the content routes. The old per-lead video service stays gone.
    allowed = {"/content/media/{media_id}/video"}
    assert not [p for p in paths if "video" in p and p not in allowed]


def _lead(db: Session) -> int:
    lead = models.Lead(company_name="Northwind Freight Example", job_title="Data Analyst")
    db.add(lead)
    db.commit()
    return lead.id


@pytest.mark.parametrize("provider", ["gamma", "graph", "heygen", ""])
def test_deck_rejects_other_providers_M8_C2(client: TestClient, db: Session, provider: str) -> None:
    lead_id = _lead(db)
    response = client.post(f"/media/leads/{lead_id}/decks", json={"provider": provider})
    assert response.status_code == 422


def test_deck_accepts_claude_M8_C2(
    client: TestClient, db: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(deck_generator, "STATIC_DIR", tmp_path / "decks")
    lead_id = _lead(db)
    for body in ({"provider": "claude"}, {}):
        response = client.post(f"/media/leads/{lead_id}/decks", json=body)
        assert response.status_code == 201, response.text
        assert response.json()["provider"] == "claude"
        assert "onedrive_item_id" not in response.json()


# ── M8-C3: only the four supported job sources ────────────────────────────────


def test_registered_job_sources_M8_C3() -> None:
    expected = {"adzuna", "theirstack", "serpapi", "jsearch"}
    assert set(job_searcher.SOURCE_FETCHERS) == expected
    assert {s.key for s in SOURCES} == expected
    for gone in ("_fetch_jooble", "_fetch_indeed", "_fetch_careerjet"):
        assert not hasattr(job_searcher, gone)


def test_status_lists_only_configured_supported_sources_M8_C3(
    monkeypatch: pytest.MonkeyPatch, db: Session
) -> None:
    for source in SOURCES:
        for name in source.env_keys:
            monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SERPAPI_KEY", "k")
    monkeypatch.setenv("INDEED_RAPIDAPI_KEY", "k")
    sources = job_searcher.get_status(db)["sources"]
    assert [s["key"] for s in sources if s["status"] == "configured"] == ["serpapi"]


# ── M8-C4: no removed env vars or packages anywhere ───────────────────────────

REMOVED_ENV = ["MSGRAPH_", "GAMMA_API_KEY", "HEYGEN", "INSTANTLY_", "SENDGRID_", "SLACK_WEBHOOK"]


def test_no_removed_env_vars_in_tracked_files_M8_C4() -> None:
    this_file = str(Path(__file__).relative_to(REPO_ROOT))
    hits: list[str] = []
    for term in REMOVED_ENV:
        result = subprocess.run(
            ["git", "grep", "-l", "-F", term, "--", ".", ":!PLAN.md", f":!{this_file}"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        hits += [f"{term}: {f}" for f in result.stdout.split()]
    assert hits == []


def test_removed_packages_are_not_required_M8_C4() -> None:
    requirements = (REPO_ROOT / "backend" / "requirements.txt").read_text().lower()
    for package in ("sendgrid", "slack", "instantly", "msal", "heygen", "gamma"):
        assert package not in requirements, package
