"""The Overview and Noise Gate pages read real data (M30)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config


def _lead(db: Session, status: str, signal: str | None) -> None:
    db.add(
        models.Lead(
            company_name=f"Co {status} {signal}",
            job_title="Analyst",
            status=models.LeadStatus[status.upper()],
            signal_category=signal,
        )
    )
    db.commit()


def _gated(db: Session, n: int) -> None:
    for i in range(n):
        db.add(
            models.NoiseGateLog(
                source="adzuna",
                company_name=f"Agency {i}",
                job_title="Analyst",
                reason_code="recruiter",
                reason="Recruiter posting",
                created_at=datetime.now(timezone.utc),
            )
        )
    db.commit()


def test_m30_c1_stats_count_real_leads_and_filtered_postings(
    client: TestClient, db: Session
) -> None:
    empty = client.get("/leads/stats").json()
    assert empty == {"draft": 0, "approved": 0, "rejected": 0, "sent": 0, "total": 0, "filtered": 0}
    keys = [c.key for c in get_config().signals.categories]
    for status in ("draft", "draft", "approved", "sent"):
        _lead(db, status, keys[0])
    _gated(db, 3)
    stats = client.get("/leads/stats").json()
    assert stats == {"draft": 2, "approved": 1, "rejected": 0, "sent": 1, "total": 4, "filtered": 3}


def test_m30_c2_overview_has_actions_signals_and_status(client: TestClient, db: Session) -> None:
    cfg = get_config().signals
    first = cfg.categories[0].key
    _lead(db, "draft", first)
    _lead(db, "approved", first)
    _lead(db, "draft", "NOT_A_CONFIGURED_KEY")
    _gated(db, 2)
    body = client.get("/overview/").json()
    assert body["stats"]["total"] == 3 and body["stats"]["filtered"] == 2
    assert body["actions"] == {
        "drafts_to_review": 2,
        "followups_due": 0,
        "unread_replies": 0,
        "filtered": 2,
    }
    counts = {s["key"]: s["count"] for s in body["signals"]}
    assert [s["key"] for s in body["signals"]] == [c.key for c in cfg.categories]
    assert counts[first] == 2 + (1 if first == cfg.fallback_category else 0)
    assert sum(counts.values()) == 3, "unknown keys count as the fallback category"
    assert {line["key"] for line in body["system"]} == {
        "search", "noise_gate", "writer", "email", "inbox",
    }  # fmt: skip


def test_m30_c3_system_status_never_shows_secrets(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMTP_PASSWORD", "super-secret-value-123")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret-value-456")
    text = client.get("/overview/").text
    assert "super-secret-value-123" not in text and "sk-secret-value-456" not in text


def test_m30_c3_status_reflects_configuration(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("SCHEDULER_ENABLED", raising=False)
    lines = {line["key"]: line for line in client.get("/overview/").json()["system"]}
    assert lines["writer"]["state"] == "warn"
    assert lines["search"]["state"] == "off"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("SCHEDULER_ENABLED", "true")
    lines = {line["key"]: line for line in client.get("/overview/").json()["system"]}
    assert lines["writer"]["state"] == "ok" and lines["search"]["state"] == "ok"


def test_m30_c4_noise_gate_rules_come_from_config(client: TestClient) -> None:
    cfg = get_config().signals
    rules = client.get("/noise-gate/rules").json()
    assert rules["staffing_agencies"] == list(cfg.noise_gate.staffing_agencies)
    assert rules["recruiter_terms"] == list(cfg.noise_gate.recruiter_terms)
    assert rules["competitors"] == list(cfg.competitors)
    assert rules["llm_layer"]["enabled"] is cfg.noise_gate.llm_layer.enabled


def test_m57_c2_a_set_key_is_not_called_ready_until_it_is_tested(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    lines = {line["key"]: line for line in client.get("/overview/").json()["system"]}
    assert lines["writer"]["detail"] == "Key set; test it in Settings → Connections"
