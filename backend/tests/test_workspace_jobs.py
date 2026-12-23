"""Scheduled jobs run for each workspace, on its own data and keys (M41)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

import main
import models
import tenancy
from services import credentials, workspace


def _workspace(db: Session, name: str, *, finished: bool) -> int:
    row = models.Workspace(name=name, created_at=datetime.now(timezone.utc))
    db.add(row)
    db.commit()
    if finished:
        with tenancy.use(row.id):
            workspace.complete_setup(db)
    return row.id


def test_m41_c1_the_scheduler_works_for_workspace_1_and_finished_workspaces(
    db: Session,
) -> None:
    ready = _workspace(db, "Ready Co", finished=True)
    _workspace(db, "Halfway Co", finished=False)
    assert main.active_workspaces() == [1, ready]


def test_m41_c1_each_job_runs_once_per_workspace_with_its_own_keys(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    ready = _workspace(db, "Ready Co", finished=True)
    with tenancy.use(ready):
        credentials.save(db, "serpapi", {"SERPAPI_KEY": "ready-co-key"})
    monkeypatch.setenv("SERPAPI_KEY", "deployment-key")
    seen: list[tuple[int, str]] = []

    async def fake_cycle() -> None:
        seen.append((tenancy.current(), credentials.get("SERPAPI_KEY")))

    monkeypatch.setattr(main.job_searcher, "run_search_cycle", fake_cycle)
    asyncio.run(main.scheduled_search())
    assert seen == [(1, "deployment-key"), (ready, "ready-co-key")]


def test_m41_c2_one_workspace_failing_does_not_stop_the_others(
    db: Session, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    second = _workspace(db, "Second Co", finished=True)
    third = _workspace(db, "Third Co", finished=True)
    seen: list[int] = []

    async def flaky(_db: Session) -> object:
        seen.append(tenancy.current())
        if tenancy.current() == second:
            raise RuntimeError("boom")

        class Result:
            def as_dict(self) -> dict[str, int]:
                return {}

        return Result()

    monkeypatch.setattr(main.followups, "run", flaky)
    asyncio.run(main.scheduled_followups())
    assert seen == [1, second, third]
    assert f"failed for workspace {second}" in caplog.text


def test_m41_c2_runs_and_usage_from_a_job_land_in_that_workspace(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    ready = _workspace(db, "Ready Co", finished=True)

    async def noop() -> None:
        return None

    monkeypatch.setattr(main.job_searcher, "run_search_cycle", noop)
    asyncio.run(main.scheduled_search())
    rows = db.execute(
        sa.select(models.Run.workspace_id)
        .where(models.Run.name == "cron:job_search")
        .execution_options(all_workspaces=True)
    ).scalars()
    assert sorted(rows) == [1, ready]


def test_m41_c2_interrupted_searches_are_marked_in_every_workspace(db: Session) -> None:
    second = _workspace(db, "Second Co", finished=False)
    now = datetime.now(timezone.utc)
    for ws in (1, second):
        with tenancy.use(ws):
            db.add(
                models.Run(
                    name="api:scraper_run", session_id=f"s{ws}", status="running", created_at=now
                )
            )
            db.commit()
    main._mark_interrupted_runs()
    db.expire_all()
    statuses = db.execute(
        sa.select(models.Run.status).execution_options(all_workspaces=True)
    ).scalars()
    assert set(statuses) == {"interrupted"}
