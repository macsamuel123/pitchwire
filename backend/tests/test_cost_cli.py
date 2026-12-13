"""M2-C13: ``make cost`` and flushing traces on exit."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

import models
from cli import cost
from fakes.langfuse import FakeLangfuse
from services import budget, llm


def _usage(db: Session, run_id: int, feature: str, micros: int, days_ago: int = 0) -> None:
    db.add(
        models.LlmUsage(
            run_id=run_id,
            feature=feature,
            model="claude-sonnet-4-6",
            input_tokens=1,
            output_tokens=1,
            cost_micros=micros,
            created_at=budget.utcnow() - timedelta(days=days_ago),
        )
    )


def test_cost_prints_today_week_feature_and_providers_M2_C13(
    db_engine: Engine, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    run = models.Run(name="api:x", session_id="s1", status="completed", created_at=budget.utcnow())
    db.add(run)
    db.flush()
    _usage(db, run.id, "pitch", 1_250_000)  # $1.25 today
    _usage(db, run.id, "deck_html", 2_000_000, days_ago=3)  # $2.00 this week
    _usage(db, run.id, "pitch", 9_000_000, days_ago=20)  # outside the week
    for provider in ("adzuna", "adzuna", "hunter"):
        db.add(
            models.ApiUsage(
                run_id=run.id, provider=provider, feature="job_search", created_at=budget.utcnow()
            )
        )
    db.commit()
    fake = FakeLangfuse()
    llm.set_langfuse_client(fake)

    assert cost.main() == 0
    out = capsys.readouterr().out

    assert "LLM spend today (UTC):      $1.25" in out
    assert "LLM spend last 7 days:      $3.25" in out
    assert "deck_html" in out and "$2.00" in out
    assert "adzuna                       2 calls" in out
    assert "hunter                       1 calls" in out
    assert fake.flushes == 1


def test_app_shutdown_flushes_traces_M2_C13() -> None:
    import main

    fake = FakeLangfuse()
    llm.set_langfuse_client(fake)
    with TestClient(main.app):
        pass
    assert fake.flushes == 1
