"""Pitches for CSV-imported leads: the notes reach the pitch, no placeholder job title leaks,
the config's call to action is used, and the greeting uses the first name."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from fakes.llm import fake_llm
from services import pitch_generator

HEADER = "company_name,company_domain,contact_name,contact_email,contact_title,country,notes\n"


def _pitch_prompt() -> str:
    return str([c for c in fake_llm.calls if c["feature"] == "pitch"][-1]["prompt"])


def test_an_imported_lead_pitch_uses_the_notes_and_no_placeholder_title(
    client: TestClient, db: Session
) -> None:
    row = "Lionsgate Patrol,lionsgate.example,Jordan Lee,,Ops Manager,CA,"
    row += "Night posts are hard to fill\n"
    client.post("/leads/import", files={"file": ("a.csv", (HEADER + row).encode())})
    prompt = _pitch_prompt()
    assert "Imported lead" not in prompt
    assert "Role they are hiring for" not in prompt
    assert "Night posts are hard to fill" in prompt
    assert "Hi Jordan," in prompt and "Hi Jordan Lee," not in prompt
    scoring = str([c for c in fake_llm.calls if c["feature"] == "scoring"][-1]["prompt"])
    assert "Imported lead" not in scoring


def test_a_job_board_lead_keeps_its_job_title() -> None:
    context = pitch_generator.LeadContext(company_name="A", job_title="Security Guard")
    _, user = pitch_generator.build_prompts(context, [])
    assert "Role they are hiring for: Security Guard" in user


def test_the_config_call_to_action_replaces_the_built_in_one(config_override) -> None:  # type: ignore[no-untyped-def]
    context = pitch_generator.LeadContext(company_name="A", job_title="B")
    _, demo = pitch_generator.build_prompts(context, [])
    assert "walkthrough of a relevant piece of work" in demo
    acme = config_override("acme_legal_ops")
    _, user = pitch_generator.build_prompts(context, [])
    assert acme.company.call_to_action in user
    assert "walkthrough of a relevant piece of work" not in user
