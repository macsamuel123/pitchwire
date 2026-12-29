"""M1-C5 and M1-C7: importing or starting the app costs nothing and creates nothing."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect


@pytest.fixture
def fake_search(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    import main

    calls: list[int] = []

    async def _fake_search_cycle() -> None:
        calls.append(1)

    monkeypatch.setattr(main.job_searcher, "run_search_cycle", _fake_search_cycle)
    return calls


def test_no_job_registered_when_flags_unset_M1_C5(
    monkeypatch: pytest.MonkeyPatch, fake_search: list[int]
) -> None:
    import main

    monkeypatch.delenv("SCHEDULER_ENABLED", raising=False)
    monkeypatch.delenv("SEARCH_ON_STARTUP", raising=False)
    with TestClient(main.app):
        jobs = main.app.state.scheduler.get_jobs()
    assert jobs == []
    assert fake_search == []


def test_scheduler_flag_registers_job_without_running_it_M1_C5(
    monkeypatch: pytest.MonkeyPatch, fake_search: list[int]
) -> None:
    import main

    monkeypatch.setenv("SCHEDULER_ENABLED", "true")
    monkeypatch.delenv("SEARCH_ON_STARTUP", raising=False)
    with TestClient(main.app):
        job_ids = [job.id for job in main.app.state.scheduler.get_jobs()]
    assert sorted(job_ids) == [
        "content",
        "followups",
        "inbox",
        "job_search",
        "signals",
        "web_leads",
    ]  # M21-C6, M22-C5, M24-C6, M49, M60
    assert fake_search == []


def test_starting_the_app_creates_no_tables_M1_C7() -> None:
    import db
    import main

    with TestClient(main.app) as client:
        client.get("/health")
    assert inspect(db.engine).get_table_names() == []
