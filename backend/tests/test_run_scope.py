"""M2-C11: each paid endpoint and the scheduled search run in their own run scope."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

import models
from fakes.langfuse import FakeLangfuse
from services import deck_generator, llm


def _lead(db: Session) -> int:
    lead = models.Lead(company_name="Northwind Freight Example", job_title="Data Analyst")
    db.add(lead)
    db.commit()
    return lead.id


def test_generate_pitch_runs_in_its_own_scope_M2_C11(client: TestClient, db: Session) -> None:
    fake = FakeLangfuse()
    llm.set_langfuse_client(fake)
    lead_id = _lead(db)

    first = client.post(f"/media/leads/{lead_id}/generate-pitch", json={})
    second = client.post(f"/media/leads/{lead_id}/generate-pitch", json={})

    assert first.status_code == 200 and second.status_code == 200
    traces = [g.trace_updates[0] for g in fake.generations]
    assert [t["name"] for t in traces] == ["api:generate_pitch", "api:generate_pitch"]
    assert traces[0]["session_id"] != traces[1]["session_id"]
    runs = db.execute(select(models.Run)).scalars().all()
    assert [(r.name, r.status) for r in runs] == [("api:generate_pitch", "completed")] * 2


def test_deck_calls_share_one_session_M2_C11(
    client: TestClient, db: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(deck_generator, "STATIC_DIR", tmp_path / "decks")
    fake = FakeLangfuse()
    llm.set_langfuse_client(fake)
    lead_id = _lead(db)

    response = client.post(f"/media/leads/{lead_id}/decks", json={})

    assert response.status_code == 201
    traces = [g.trace_updates[0] for g in fake.generations]
    assert [g.start["name"] for g in fake.generations] == [
        "deck_research",
        "deck_use_cases",
        "deck_html",
    ]
    assert {t["name"] for t in traces} == {"api:decks_create"}
    assert len({t["session_id"] for t in traces}) == 1
    usage = db.execute(select(models.LlmUsage)).scalars().all()
    assert len({row.run_id for row in usage}) == 1


def test_scraper_run_is_scoped_M2_C11(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import routers.scraper as scraper_router

    seen: list[str] = []

    async def _fake_cycle(**_: object) -> dict:
        from services import budget

        seen.append(budget.current_run().name)
        return {"created": 0, "irrelevant": 0, "skipped": 0, "last_run": ""}

    monkeypatch.setattr(scraper_router.job_searcher, "run_search_cycle", _fake_cycle)
    client.post("/scraper/run", json={})
    assert seen == ["api:scraper_run"]


def test_scheduled_search_runs_as_cron_job_search_M2_C11(
    db_engine: Engine, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import main
    from services import budget

    seen: list[str] = []

    async def _fake_cycle() -> None:
        seen.append(budget.current_run().name)

    monkeypatch.setattr(main.job_searcher, "run_search_cycle", _fake_cycle)
    asyncio.run(main.scheduled_search())
    assert seen == ["cron:job_search"]
    run = db.execute(select(models.Run)).scalar_one()
    assert (run.name, run.status) == ("cron:job_search", "completed")


def test_budget_exceeded_maps_to_402(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAX_COST_PER_RUN_USD", "0")
    lead_id = _lead(db)
    response = client.post(f"/media/leads/{lead_id}/generate-pitch", json={})
    assert response.status_code == 402
    assert response.json()["cap"] == "per_run"
