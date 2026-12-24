"""M5-C2: GET /spend returns integer micro-dollar totals, caps and paid-API calls."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
from services import budget


def _seed(db: Session) -> None:
    now = budget.utcnow()
    run = models.Run(name="api:x", session_id="s1", status="completed", created_at=now)
    db.add(run)
    db.flush()

    def usage(feature: str, micros: int, days_ago: int = 0) -> None:
        db.add(
            models.LlmUsage(
                run_id=run.id,
                feature=feature,
                model="claude-sonnet-4-6",
                input_tokens=1,
                output_tokens=1,
                cost_micros=micros,
                created_at=now - timedelta(days=days_ago),
            )
        )

    usage("pitch", 400_000)
    usage("pitch", 100_000)
    usage("deck_html", 1_500_000, days_ago=2)
    usage("lead_embedding", 7, days_ago=9)  # outside the 7-day window
    for provider, days_ago in [("adzuna", 0), ("adzuna", 0), ("hunter", 0), ("hunter", 3)]:
        db.add(
            models.ApiUsage(
                run_id=run.id,
                provider=provider,
                feature="job_search",
                created_at=now - timedelta(days=days_ago),
            )
        )
    db.commit()


def test_spend_summary_values_M5_C2(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAX_COST_PER_RUN_USD", "1.50")
    monkeypatch.setenv("MAX_COST_PER_DAY_USD", "4.00")
    _seed(db)

    response = client.get("/spend")

    assert response.status_code == 200
    assert response.json() == {
        "today_micros": 500_000,
        "week_micros": 2_000_000,
        "by_feature": [
            {"feature": "deck_html", "micros": 1_500_000},
            {"feature": "pitch", "micros": 500_000},
        ],
        "caps": {"per_run_micros": 1_500_000, "per_day_micros": 4_000_000},
        "remaining_today_micros": 3_500_000,
        "paid_api_calls_today": [
            {"provider": "adzuna", "count": 2},
            {"provider": "hunter", "count": 1},
        ],
        "by_route": [],  # these rows predate routing (M55)
    }


def test_spend_values_are_all_integers_M5_C2(client: TestClient, db: Session) -> None:
    _seed(db)
    body = client.get("/spend").json()

    def walk(value: object) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key not in {"feature", "provider"}:
                    walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        else:
            assert type(value) is int, value

    walk(body)


def test_spend_with_no_usage_uses_default_caps_M5_C2(client: TestClient) -> None:
    body = client.get("/spend").json()
    assert body["today_micros"] == 0
    assert body["caps"] == {"per_run_micros": 2_000_000, "per_day_micros": 10_000_000}
    assert body["remaining_today_micros"] == 10_000_000
    assert body["by_feature"] == [] and body["paid_api_calls_today"] == []


def test_remaining_never_goes_negative(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAX_COST_PER_DAY_USD", "0.10")
    _seed(db)
    assert client.get("/spend").json()["remaining_today_micros"] == 0


def test_spend_needs_the_token(client: TestClient) -> None:
    assert TestClient(client.app).get("/spend").status_code == 401
