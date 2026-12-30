"""M21: follow-ups that thread, wait for approval, pass the gate and stop when they must."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email import message_from_string
from pathlib import Path

import pytest
from conftest import downgrade, mark_verified, migrate
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

import models
from consultancy import schema
from fakes.llm import fake_llm
from fakes.smtp import fake_smtp
from services import budget, followups

TO = "jordan@lionsgate.example"
SUBJECT = "Night-shift cover at Lionsgate"


@pytest.fixture(autouse=True)
def _signing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UNSUBSCRIBE_SECRET", "test-unsubscribe-secret-0123456789")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://api.harborline.example")


def _sent_lead(client: TestClient, db: Session, country: str | None = "CA") -> models.Lead:
    """A lead whose first email went out through the real send path."""
    lead = models.Lead(
        company_name="Lionsgate Patrol",
        job_title="Security Guard",
        status=models.LeadStatus.APPROVED,
        draft_pitch_text="Hi Jordan,\n\nShort first email.\n\nAvery",
        contact_name="Jordan Lee",
        contact_email=TO,
    )
    db.add(lead)
    db.commit()
    db.add(models.ContactIntel(lead_id=lead.id, email=TO, country=country))
    db.commit()
    mark_verified(db, TO)
    response = client.post(
        f"/outreach/leads/{lead.id}/send-pitch", json={"to_email": TO, "subject": SUBJECT}
    )
    assert response.status_code == 200, response.text
    db.expire_all()
    return lead


def _age(db: Session, lead: models.Lead, days: int) -> None:
    """Pretend every sent email of this lead went out ``days`` days ago."""
    db.expire_all()  # the API wrote through its own session
    for row in db.execute(
        select(models.Outreach).where(models.Outreach.lead_id == lead.id)
    ).scalars():
        if row.sent_at:
            row.sent_at = row.sent_at - timedelta(days=days)
    db.commit()


def _rows(db: Session, lead: models.Lead) -> list[models.Outreach]:
    db.expire_all()
    query = select(models.Outreach).where(models.Outreach.lead_id == lead.id)
    return list(db.execute(query.order_by(models.Outreach.step)).scalars())


def _run(client: TestClient) -> dict[str, int]:
    response = client.post("/outreach/followups/run")
    assert response.status_code == 200, response.text
    return response.json()


def _suppression(**where: str) -> models.Suppression:
    return models.Suppression(
        **where, source="test", reason="unsubscribe", created_at=datetime.now(timezone.utc)
    )


def _body(sent: dict[str, object]) -> str:
    """The decoded text part of a captured message."""
    message = message_from_string(str(sent["message"]))
    for part in message.walk():
        if part.get_content_type() == "text/plain":
            return part.get_payload(decode=True).decode()  # type: ignore[union-attr]
    return ""


def _llm_calls(feature: str) -> list[dict[str, object]]:
    return [c for c in fake_llm.calls if c["feature"] == feature]


# ── M21-C1: config ────────────────────────────────────────────────────────────


def test_demo_config_has_two_followups_that_need_approval_M21_C1() -> None:
    assert followups.steps() == [3, 5]
    assert followups.require_approval() is True


@pytest.mark.parametrize(
    "outreach",
    [
        {"followups": [{"after_business_days": 2}] * 4},
        {"followups": [{"after_business_days": 0}]},
        {"followups": [{"after_business_days": 31}]},
        {"followups": [{"days": 3}]},
        {"require_approval": "sometimes"},
    ],
)
def test_bad_followup_settings_are_refused_M21_C1(outreach: dict) -> None:  # type: ignore[type-arg]
    with pytest.raises(ValidationError):
        schema.OutreachSettings.model_validate(outreach)


def test_no_followups_section_means_no_followups_M21_C1() -> None:
    settings = schema.OutreachSettings.model_validate({})
    assert settings.followups == [] and settings.require_approval is True


@pytest.mark.parametrize(
    ("start", "days", "expected"),
    [
        (datetime(2026, 12, 14, 9), 3, datetime(2026, 12, 17, 9)),  # Mon + 3 = Thu
        (datetime(2026, 12, 18, 9), 1, datetime(2026, 12, 21, 9)),  # Fri + 1 = Mon
        (datetime(2026, 12, 19, 9), 1, datetime(2026, 12, 21, 9)),  # Sat + 1 = Mon
        (datetime(2026, 12, 17, 9), 5, datetime(2026, 12, 24, 9)),  # Thu + 5 = next Thu
    ],
)
def test_business_days_skip_weekends_M21_C1(start: datetime, days: int, expected: datetime) -> None:
    assert followups.add_business_days(start, days) == expected.replace(tzinfo=timezone.utc)


# ── M21-C2: threading data ────────────────────────────────────────────────────


def test_the_first_email_is_stored_as_step_zero_with_its_message_id_M21_C2(
    client: TestClient, db: Session
) -> None:
    lead = _sent_lead(client, db)
    (first,) = _rows(db, lead)
    assert (first.step, first.to_email, first.subject, first.thread_subject) == (
        0,
        TO,
        SUBJECT,
        SUBJECT,
    )
    sent = message_from_string(str(fake_smtp.sent[-1]["message"]))
    assert first.message_id and sent["Message-ID"] == first.message_id
    assert first.message_id.endswith("@harborline.example>")


def test_migration_012_keeps_existing_outreach_as_first_emails_M21_C2(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'm.db'}"
    migrate(url, "011")
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO leads (id, company_name, job_title, status, created_at) "
                    "VALUES (1, 'A', 'B', 'SENT', :now)"
                ),
                {"now": datetime(2026, 12, 1)},
            )
            conn.execute(
                text(
                    "INSERT INTO outreach (id, lead_id, draft_text, outreach_status, created_at) "
                    "VALUES (1, 1, 'Hello', 'SENT', :now)"
                ),
                {"now": datetime(2026, 12, 1)},
            )
        migrate(url, "012")
        with engine.begin() as conn:
            assert conn.execute(text("SELECT step, outreach_status FROM outreach")).one() == (
                0,
                "SENT",
            )
            conn.execute(
                text(
                    "INSERT INTO outreach (lead_id, draft_text, outreach_status, step, created_at) "
                    "VALUES (1, 'F1', 'PENDING', 1, :now)"
                ),
                {"now": datetime(2026, 12, 2)},
            )
            with pytest.raises(Exception):
                conn.execute(
                    text(
                        "INSERT INTO outreach (lead_id, draft_text, outreach_status, step, "
                        "created_at) VALUES (1, 'F1 again', 'PENDING', 1, :now)"
                    ),
                    {"now": datetime(2026, 12, 2)},
                )
        downgrade(url, "011")
        with engine.begin() as conn:
            assert conn.execute(text("SELECT count(*) FROM outreach")).scalar() == 2
            columns = [r[1] for r in conn.execute(text("PRAGMA table_info(outreach)"))]
        assert "step" not in columns and "message_id" not in columns
        migrate(url)
    finally:
        engine.dispose()


# ── M21-C3: drafting when due ─────────────────────────────────────────────────


def test_nothing_is_drafted_before_the_step_is_due_M21_C3(client: TestClient, db: Session) -> None:
    _sent_lead(client, db)
    assert _run(client) == {"drafted": 0, "sent": 0, "stopped": 0}
    assert _llm_calls("followup") == []


def test_a_due_followup_is_drafted_in_the_thread_M21_C3(client: TestClient, db: Session) -> None:
    lead = _sent_lead(client, db)
    _age(db, lead, 7)
    assert _run(client)["drafted"] == 1
    first, draft = _rows(db, lead)
    assert draft.step == 1
    assert draft.outreach_status is models.OutreachStatus.PENDING
    assert draft.subject == f"Re: {SUBJECT}"
    assert draft.to_email == TO
    assert draft.draft_text.startswith("Hi,")
    (call,) = _llm_calls("followup")
    prompt = str(call["prompt"])
    assert "Short first email." in prompt
    assert "Unsubscribe" not in prompt, "the footer is not part of the thread the model sees"
    assert "follow-up 1 of 2" in prompt.lower()
    assert fake_smtp.sent[-1]["subject"] == SUBJECT, "drafting sends nothing"


def test_running_twice_drafts_one_followup_per_step_M21_C3(client: TestClient, db: Session) -> None:
    lead = _sent_lead(client, db)
    _age(db, lead, 7)
    _run(client)
    assert _run(client)["drafted"] == 0
    assert [r.step for r in _rows(db, lead)] == [0, 1]
    assert len(_llm_calls("followup")) == 1


def test_a_concurrent_duplicate_draft_is_refused_by_the_database_M21_C3(
    client: TestClient, db: Session
) -> None:
    lead = _sent_lead(client, db)
    _age(db, lead, 7)
    ready, _ = followups.due(db)
    with budget.run_scope("api:test"):
        assert followups.draft(db, ready[0]) is not None
        assert followups.draft(db, ready[0]) is None  # the unique (lead_id, step) index
    assert [r.step for r in _rows(db, lead)] == [0, 1]


def test_step_two_is_timed_from_step_one_and_is_the_last_M21_C3(
    client: TestClient, db: Session
) -> None:
    lead = _sent_lead(client, db)
    _age(db, lead, 7)
    _run(client)
    draft = _rows(db, lead)[1]
    assert client.post(f"/outreach/followups/{draft.id}/approve").status_code == 200
    assert _run(client)["drafted"] == 0, "step 2 is 5 business days after step 1"
    _age(db, lead, 8)
    assert _run(client)["drafted"] == 1
    assert "This is the last email" in str(_llm_calls("followup")[-1]["prompt"])
    last = _rows(db, lead)[2]
    client.post(f"/outreach/followups/{last.id}/approve")
    _age(db, lead, 30)
    assert _run(client)["drafted"] == 0, "no step 3 in the demo config"


# ── M21-C4: approval and sending ──────────────────────────────────────────────


def _draft(client: TestClient, db: Session, country: str | None = "CA") -> models.Outreach:
    lead = _sent_lead(client, db, country)
    _age(db, lead, 7)
    _run(client)
    return _rows(db, lead)[1]


def test_an_approved_followup_is_sent_in_the_thread_M21_C4(client: TestClient, db: Session) -> None:
    draft = _draft(client, db)
    first = _rows(db, db.get(models.Lead, draft.lead_id))[0]  # type: ignore[arg-type]
    response = client.post(f"/outreach/followups/{draft.id}/approve")
    assert response.json() == {"id": draft.id, "status": "SENT"}
    sent = message_from_string(str(fake_smtp.sent[-1]["message"]))
    assert sent["Subject"] == f"Re: {SUBJECT}"
    assert sent["In-Reply-To"] == first.message_id
    assert sent["References"] == first.message_id
    db.expire_all()
    row = db.get(models.Outreach, draft.id)
    assert row is not None and row.outreach_status is models.OutreachStatus.SENT
    assert row.message_id == sent["Message-ID"]
    assert "Unsubscribe" in row.draft_text, "the stored message is what was sent, footer included"
    audits = db.execute(
        select(models.ComplianceAudit).where(models.ComplianceAudit.outreach_id == draft.id)
    ).scalars()
    assert {a.rule_id for a in audits} >= {"ca-unsubscribe", "ca-verified-email"}
    events = db.execute(
        select(models.LeadEvent).where(models.LeadEvent.type == "followup_sent")
    ).scalars()
    assert [e.detail for e in events] == [f"step 1 to {TO}"]


def test_a_blocked_followup_is_not_sent_and_stays_approved_M21_C4(
    client: TestClient, db: Session
) -> None:
    draft = _draft(client, db)
    mark_verified(db, TO, "invalid")
    count = len(fake_smtp.sent)
    response = client.post(f"/outreach/followups/{draft.id}/approve")
    assert response.status_code == 409
    assert {r["rule_id"] for r in response.json()["failed"]} == {"ca-verified-email"}
    assert len(fake_smtp.sent) == count
    db.expire_all()
    assert db.get(models.Outreach, draft.id).outreach_status is models.OutreachStatus.APPROVED  # type: ignore[union-attr]


def test_a_reply_prefix_is_not_a_deceptive_subject_M21_C4(client: TestClient, db: Session) -> None:
    """Unknown country: every region's rules apply, including the US ban on a fake "RE:"."""
    draft = _draft(client, db, country=None)
    response = client.post(f"/outreach/followups/{draft.id}/approve")
    assert response.status_code == 200, response.text


def test_an_smtp_failure_returns_502_and_keeps_the_draft_M21_C4(
    client: TestClient, db: Session
) -> None:
    draft = _draft(client, db)
    fake_smtp.fail_with = "connection refused"
    response = client.post(f"/outreach/followups/{draft.id}/approve")
    assert response.status_code == 502
    db.expire_all()
    assert db.get(models.Outreach, draft.id).outreach_status is models.OutreachStatus.APPROVED  # type: ignore[union-attr]
    assert client.post(f"/outreach/followups/{draft.id}/approve").status_code == 200


def test_without_required_approval_a_due_followup_is_sent_at_once_M21_C4(
    client: TestClient, db: Session, config_override
) -> None:  # type: ignore[no-untyped-def]
    config_override("acme_legal_ops")
    lead = _sent_lead(client, db, country="US")
    _age(db, lead, 10)
    assert _run(client) == {"drafted": 1, "sent": 1, "stopped": 0}
    assert _rows(db, lead)[1].outreach_status is models.OutreachStatus.SENT


def test_editing_a_draft_saves_it_and_empty_text_is_refused_M21_C4(
    client: TestClient, db: Session
) -> None:
    draft = _draft(client, db)
    edited = client.patch(f"/outreach/followups/{draft.id}", json={"draft_text": "Edited body"})
    assert edited.status_code == 200
    assert edited.json()["draft_text"] == "Edited body"
    assert (
        client.patch(f"/outreach/followups/{draft.id}", json={"draft_text": " "}).status_code == 422
    )
    client.post(f"/outreach/followups/{draft.id}/approve")
    assert "Edited body" in _body(fake_smtp.sent[-1])
    assert (
        client.patch(f"/outreach/followups/{draft.id}", json={"draft_text": "x"}).status_code == 409
    )


def test_a_first_email_is_not_a_followup_M21_C4(client: TestClient, db: Session) -> None:
    lead = _sent_lead(client, db)
    first = _rows(db, lead)[0]
    assert client.post(f"/outreach/followups/{first.id}/approve").status_code == 404
    assert client.post("/outreach/followups/99999/approve").status_code == 404


def test_approve_all_sends_each_and_reports_the_blocked_M21_C4(
    client: TestClient, db: Session
) -> None:
    ok = _draft(client, db)
    other = models.Lead(
        company_name="Harbourview",
        job_title="Guard",
        status=models.LeadStatus.APPROVED,
        draft_pitch_text="Hello",
        contact_email="sam@harbourview.example",
    )
    db.add(other)
    db.commit()
    db.add(models.ContactIntel(lead_id=other.id, email=other.contact_email, country="CA"))
    db.commit()
    mark_verified(db, "sam@harbourview.example")
    client.post(
        f"/outreach/leads/{other.id}/send-pitch",
        json={"to_email": "sam@harbourview.example", "subject": "Hello"},
    )
    _age(db, other, 7)
    _run(client)
    mark_verified(db, "sam@harbourview.example", "invalid")
    blocked = _rows(db, other)[1]
    body = client.post("/outreach/followups/approve-all").json()
    assert body["sent"] == [ok.id]
    assert [b["id"] for b in body["blocked"]] == [blocked.id]
    assert "not verified" in body["blocked"][0]["reason"]


# ── M21-C5: stopping ──────────────────────────────────────────────────────────


def test_a_reply_stops_the_sequence_and_cancels_the_draft_M21_C5(
    client: TestClient, db: Session
) -> None:
    draft = _draft(client, db)
    first = _rows(db, db.get(models.Lead, draft.lead_id))[0]  # type: ignore[arg-type]
    first.replied_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    count = len(fake_smtp.sent)
    response = client.post(f"/outreach/followups/{draft.id}/approve")
    assert response.status_code == 409
    assert len(fake_smtp.sent) == count
    db.expire_all()
    row = db.get(models.Outreach, draft.id)
    assert row is not None
    assert (row.outreach_status, row.stopped_reason) == (models.OutreachStatus.CANCELLED, "replied")
    lead = db.get(models.Lead, draft.lead_id)
    assert lead is not None and lead.sequence_stopped_reason == "replied"
    assert client.get("/outreach/followups").json() == []


@pytest.mark.parametrize("by", ["email", "domain"])
def test_a_suppression_stops_the_sequence_before_drafting_M21_C5(
    client: TestClient, db: Session, by: str
) -> None:
    lead = _sent_lead(client, db)
    _age(db, lead, 7)
    if by == "email":
        db.add(
            models.Suppression(
                email=TO, source="test", reason="unsubscribe", created_at=datetime.now(timezone.utc)
            )
        )
    else:
        db.add(
            models.Suppression(
                domain="lionsgate.example",
                source="test",
                reason="manual",
                created_at=datetime.now(timezone.utc),
            )
        )
    db.commit()
    assert _run(client) == {"drafted": 0, "sent": 0, "stopped": 1}
    assert _llm_calls("followup") == []
    db.expire_all()
    assert db.get(models.Lead, lead.id).sequence_stopped_reason == "suppressed"  # type: ignore[union-attr]


def test_a_bounce_stops_the_sequence_M21_C5(client: TestClient, db: Session) -> None:
    lead = _sent_lead(client, db)
    first = _rows(db, lead)[0]
    first.outreach_status = models.OutreachStatus.BOUNCED
    db.commit()
    _age(db, lead, 7)
    assert _run(client)["stopped"] == 1
    db.expire_all()
    assert db.get(models.Lead, lead.id).sequence_stopped_reason == "bounced"  # type: ignore[union-attr]


def test_the_operator_can_stop_a_sequence_and_it_stays_stopped_M21_C5(
    client: TestClient, db: Session
) -> None:
    draft = _draft(client, db)
    body = client.post(f"/leads/{draft.lead_id}/sequence/stop").json()
    assert body["stopped_reason"] == "stopped_by_operator"
    assert [s["status"] for s in body["steps"]] == ["sent", "cancelled", "cancelled"]
    count = len(fake_smtp.sent)
    assert client.post(f"/outreach/followups/{draft.id}/approve").status_code == 409
    assert len(fake_smtp.sent) == count
    _age(db, db.get(models.Lead, draft.lead_id), 30)  # type: ignore[arg-type]
    assert _run(client)["drafted"] == 0
    # A second stop keeps the first reason
    db.add(
        models.Suppression(
            email=TO, source="test", reason="unsubscribe", created_at=datetime.now(timezone.utc)
        )
    )
    db.commit()
    again = client.post(f"/leads/{draft.lead_id}/sequence/stop").json()
    assert again["stopped_reason"] == "stopped_by_operator"
    events = db.execute(
        select(models.LeadEvent).where(models.LeadEvent.type == "sequence_stopped")
    ).scalars()
    assert len(list(events)) == 1


# ── M21-C6: preview, run, timeline ────────────────────────────────────────────


def test_preview_lists_what_is_due_and_writes_nothing_M21_C6(
    client: TestClient, db: Session
) -> None:
    lead = _sent_lead(client, db)
    _age(db, lead, 7)
    before = db.execute(select(models.Outreach)).scalars().all()
    calls = len(fake_llm.calls)
    preview = client.get("/outreach/followups/preview").json()
    assert [(p["lead_id"], p["step"]) for p in preview] == [(lead.id, 1)]
    db.expire_all()
    assert len(db.execute(select(models.Outreach)).scalars().all()) == len(before)
    assert len(fake_llm.calls) == calls


def test_the_timeline_shows_sent_drafted_and_scheduled_steps_M21_C6(
    client: TestClient, db: Session
) -> None:
    lead = _sent_lead(client, db)
    timeline = client.get(f"/leads/{lead.id}/sequence").json()
    assert [s["status"] for s in timeline["steps"]] == ["sent", "scheduled", "scheduled"]
    assert timeline["steps"][1]["due_at"] is not None
    assert timeline["steps"][2]["due_at"] is None, "step 2 is timed from step 1, not sent yet"
    _age(db, lead, 7)
    _run(client)
    timeline = client.get(f"/leads/{lead.id}/sequence").json()
    assert [s["status"] for s in timeline["steps"]] == ["sent", "drafted", "scheduled"]


def test_a_lead_never_sent_has_an_empty_timeline_M21_C6(client: TestClient, db: Session) -> None:
    lead = models.Lead(company_name="A", job_title="B")
    db.add(lead)
    db.commit()
    assert client.get(f"/leads/{lead.id}/sequence").json()["steps"] == []


# ── Follow-up link (config) ───────────────────────────────────────────────────


def test_a_configured_link_is_added_exactly_and_the_model_never_writes_it(
    client: TestClient, db: Session
) -> None:
    from consultancy.loader import get_config

    step = get_config().company.outreach.followups[0]
    assert step.link and step.link_note
    lead = _sent_lead(client, db)
    _age(db, lead, 7)
    _run(client)
    _, draft = _rows(db, lead)
    assert draft.draft_text.endswith(f"\n\n{step.link}")
    (call,) = _llm_calls("followup")
    prompt = str(call["prompt"])
    assert step.link_note in prompt
    assert step.link not in prompt


def test_a_link_needs_a_note_and_must_be_https() -> None:
    import pytest
    from pydantic import ValidationError

    from consultancy.schema import FollowupStep

    with pytest.raises(ValidationError, match="link_note"):
        FollowupStep(after_business_days=3, link="https://x.example/demo")
    with pytest.raises(ValidationError):
        FollowupStep(after_business_days=3, link="http://x.example/demo", link_note="a demo")
    assert FollowupStep(after_business_days=3).link == ""


# -- M66: the follow-up cap -> no_reply (opt-in; default off) -------------------


def _cap(monkeypatch, days):  # type: ignore[no-untyped-def]
    """Force company.outreach.max_followup_days, keeping the config's other fields intact."""
    from types import SimpleNamespace

    from consultancy.loader import get_config

    real = get_config().company.outreach
    outreach = SimpleNamespace(
        max_followup_days=days,
        followups=real.followups,
        require_approval=real.require_approval,
        out_of_office_delay_business_days=real.out_of_office_delay_business_days,
    )
    monkeypatch.setattr(
        followups, "get_config", lambda: SimpleNamespace(company=SimpleNamespace(outreach=outreach))
    )


def test_m66_c1_silent_lead_past_the_cap_stops_as_no_reply(
    client: TestClient, db: Session, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    """A sent lead with no reply, older than the cap, stops with reason no_reply."""
    lead = _sent_lead(client, db)
    _age(db, lead, 15)
    _cap(monkeypatch, 14)
    assert followups.stop_reason(db, lead) == followups.NO_REPLY
    _ready, stopping = followups.due(db)
    assert any(lead_.id == lead.id and reason == followups.NO_REPLY for lead_, reason in stopping)


def test_m66_c2_within_the_cap_does_not_stop(client: TestClient, db: Session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    lead = _sent_lead(client, db)
    _age(db, lead, 5)
    _cap(monkeypatch, 14)
    assert followups.stop_reason(db, lead) is None


def test_m66_c3_a_reply_takes_precedence_over_the_cap(
    client: TestClient, db: Session, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    """An old lead that replied stops as replied, not no_reply."""
    lead = _sent_lead(client, db)
    _age(db, lead, 30)
    rows = _rows(db, lead)
    rows[0].replied_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    _cap(monkeypatch, 14)
    assert followups.stop_reason(db, lead) == followups.REPLIED


def test_m66_c4_null_cap_disables_the_ceiling(client: TestClient, db: Session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """With max_followup_days null (the default), an old silent lead is not stopped."""
    lead = _sent_lead(client, db)
    _age(db, lead, 90)
    _cap(monkeypatch, None)
    assert followups.stop_reason(db, lead) is None
