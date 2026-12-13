"""M2-C8 and M2-C9: spend caps and the owner alert."""

from __future__ import annotations

import json
import logging

import httpx
import pytest
import respx
from sqlalchemy import Engine
from sqlalchemy.orm import Session

import models
from fakes.llm import fake_llm
from services import budget, llm

WEBHOOK = "https://alerts.example/hook"
ALERT_KEYS = {"run_id", "run_name", "cap", "spent_micros", "limit_micros"}


def _seed_spend(db: Session, micros: int, run_id: int | None = None) -> None:
    if run_id is None:
        other = models.Run(
            name="api:earlier", session_id="earlier", status="completed", created_at=budget.utcnow()
        )
        db.add(other)
        db.flush()
        run_id = other.id
    db.add(
        models.LlmUsage(
            run_id=run_id,
            feature="seed",
            model="claude-sonnet-4-6",
            input_tokens=0,
            output_tokens=0,
            cost_micros=micros,
            created_at=budget.utcnow(),
        )
    )
    db.commit()


def test_per_run_cap_stops_the_next_call_M2_C8(
    db_engine: Engine, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAX_COST_PER_RUN_USD", "0.01")  # 10,000 micros
    with pytest.raises(budget.BudgetExceeded) as raised:
        with budget.run_scope("api:test") as run:
            _seed_spend(db, 9_000, run.run_id)
            llm.complete("pitch", "hello", max_tokens=400)  # worst case 6,003 micros
    assert raised.value.cap == budget.CAP_PER_RUN
    assert fake_llm.calls == []
    db.expire_all()
    assert db.get(models.Run, run.run_id).status == "budget_exceeded"  # type: ignore[union-attr]


def test_per_day_cap_counts_every_run_today_M2_C8(
    db_engine: Engine, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAX_COST_PER_DAY_USD", "0.05")  # 50,000 micros
    _seed_spend(db, 49_000)  # spent by an earlier run today
    with pytest.raises(budget.BudgetExceeded) as raised:
        with budget.run_scope("api:test") as run:
            llm.complete("pitch", "hello", max_tokens=400)
    assert raised.value.cap == budget.CAP_PER_DAY
    assert fake_llm.calls == []
    db.expire_all()
    assert db.get(models.Run, run.run_id).status == "budget_exceeded"  # type: ignore[union-attr]


def test_unset_caps_use_defaults_not_unlimited_M2_C8(
    db_engine: Engine, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MAX_COST_PER_RUN_USD", raising=False)
    monkeypatch.setenv("MAX_COST_PER_DAY_USD", "")
    assert budget.usd_cap_micros("MAX_COST_PER_RUN_USD") == 2_000_000
    assert budget.usd_cap_micros("MAX_COST_PER_DAY_USD") == 10_000_000
    with pytest.raises(budget.BudgetExceeded):
        with budget.run_scope("api:test") as run:
            _seed_spend(db, 1_999_000, run.run_id)
            llm.complete("pitch", "hello", max_tokens=400)
    assert fake_llm.calls == []


def test_calls_under_the_cap_go_through(db_engine: Engine) -> None:
    with budget.run_scope("api:test"):
        llm.complete("pitch", "hello", max_tokens=400)
    assert len(fake_llm.calls) == 1


@respx.mock
def test_alert_fires_once_with_only_the_five_keys_M2_C9(
    db_engine: Engine,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv("OWNER_ALERT_WEBHOOK_URL", WEBHOOK)
    monkeypatch.setenv("MAX_COST_PER_RUN_USD", "0.01")
    route = respx.post(WEBHOOK).mock(return_value=httpx.Response(204))
    with caplog.at_level(logging.ERROR, logger="services.alerts"):
        with budget.run_scope("api:generate_pitch") as run:
            _seed_spend(db, 9_000, run.run_id)
            for _ in range(3):
                with pytest.raises(budget.BudgetExceeded):
                    llm.complete("pitch", "Pitch Northwind Freight Example", max_tokens=400)

    assert route.call_count == 1
    payload = json.loads(route.calls[0].request.content)
    assert set(payload) == ALERT_KEYS
    assert payload == {
        "run_id": run.run_id,
        "run_name": "api:generate_pitch",
        "cap": "per_run",
        "spent_micros": 9_000,
        "limit_micros": 10_000,
    }
    assert "Northwind" not in route.calls[0].request.content.decode()
    assert fake_llm.calls == []
    assert any(r.levelno == logging.ERROR for r in caplog.records)


def test_alert_logs_without_a_webhook_M2_C9(
    db_engine: Engine,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.delenv("OWNER_ALERT_WEBHOOK_URL", raising=False)
    monkeypatch.setenv("MAX_COST_PER_RUN_USD", "0")
    with caplog.at_level(logging.ERROR, logger="services.alerts"):
        with pytest.raises(budget.BudgetExceeded):
            with budget.run_scope("api:test"):
                llm.complete("pitch", "hello", max_tokens=10)
    assert "Budget cap tripped" in caplog.text
