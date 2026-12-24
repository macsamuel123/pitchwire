"""M17-C3: a different config changes behaviour end to end, with no code change."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from consultancy.seed import seed
from fakes.llm import fake_llm

POSTING = (
    "company_name,company_domain,contact_name,contact_email,contact_title,country,notes\n"
    "Brightline Legal Example,brightline-legal.example,,,,US,"
    "Our in-house team is drowning in a contract management backlog; CLM rollout planned\n"
)


def test_the_acme_legal_ops_config_drives_the_whole_pipeline_M17_C3(
    client: TestClient, db: Session, config_override, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    acme = config_override("acme_legal_ops")
    seed(db)  # make seed: load acme's case studies
    monkeypatch.setenv("UNSUBSCRIBE_SECRET", "test-unsubscribe-secret-0123456789")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://api.acme.example")

    # The public config is acme's
    assert client.get("/config/public").json()["company"]["name"] == acme.company.name

    # A legal-ops company through the real import → pipeline path
    body = client.post(
        "/leads/import", files={"file": ("acme.csv", POSTING.encode(), "text/csv")}
    ).json()
    assert body["created"] == 1, body
    lead_id = client.get("/leads/").json()["items"][0]["id"]
    lead = client.get(f"/leads/{lead_id}").json()

    # acme's signal key and scoring pack
    assert lead["signal_category"] == "CONTRACT_BACKLOG"
    assert lead["score"]["pack_name"] == "Legal operations maturity"

    # acme turns research on; it runs on tap, and then the pitch waits for a person
    stages = {s["stage"]: s["status"] for s in lead["stages"]}
    assert stages["research"] == "skipped"
    assert client.post(f"/leads/{lead_id}/research/run").status_code == 200
    stages = {s["stage"]: s["status"] for s in client.get(f"/leads/{lead_id}").json()["stages"]}
    assert (stages["research"], stages["pitch"]) == ("done", "waiting_review")
    approved = client.post(f"/leads/{lead_id}/research/approve", json={"removed_claims": []})
    assert approved.status_code == 200, approved.text

    # acme's case study reaches the pitch
    pitch_prompt = str([c for c in fake_llm.calls if c["feature"] == "pitch"][-1]["prompt"])
    assert acme.case_studies[0].title in pitch_prompt
    assert "Harborline" not in pitch_prompt

    # acme's compliance rules decide the send
    check = client.post(
        f"/outreach/leads/{lead_id}/compliance-check",
        json={"to_email": "gc@brightline-legal.example", "subject": "Contract backlog"},
    ).json()
    rule_ids = {r["rule_id"] for r in check["results"]} - {"builtin-suppression"}
    assert rule_ids and all(r.startswith("us-") for r in rule_ids), rule_ids
    assert not any(r.startswith("ca-") for r in rule_ids), "none of the demo's Canadian rules"
    assert "us-verified-email" in rule_ids and check["passed"] is False
