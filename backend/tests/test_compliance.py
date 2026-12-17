"""M15: the compliance gate by region, unsubscribe and suppression."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from conftest import mark_verified
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from fakes.smtp import fake_smtp
from models import LeadStatus
from services import compliance

TO = "avery@northwind.example"


@pytest.fixture(autouse=True)
def _signing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UNSUBSCRIBE_SECRET", "test-unsubscribe-secret-0123456789")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://api.harborline.example")


def _lead(
    db: Session, status: LeadStatus = LeadStatus.APPROVED, country: str | None = "CA", **kw: Any
) -> models.Lead:
    lead = models.Lead(
        company_name="Northwind Freight",
        job_title="Supply Chain Analyst",
        status=status,
        draft_pitch_text="Saw your posting. Happy to share how we cut mis-picks.",
        contact_email=TO,
        **kw,
    )
    db.add(lead)
    db.commit()
    db.add(models.ContactIntel(lead_id=lead.id, email=TO, country=country))
    db.commit()
    mark_verified(db, TO)
    return lead


def _message(
    db: Session, lead: models.Lead, subject: str = "Pick accuracy", body: str | None = None
):  # type: ignore[no-untyped-def]
    return compliance.build_final_message(lead, TO, subject, body or lead.draft_pitch_text or "")


def _failed(results: list[compliance.RuleResult]) -> set[str]:
    return {r.rule_id for r in results if not r.passed}


def _send(client: TestClient, lead_id: int, **body: Any):  # type: ignore[no-untyped-def]
    return client.post(
        f"/outreach/leads/{lead_id}/send-pitch",
        json={"to_email": TO, "subject": "Pick accuracy", **body},
    )


# ── M15-C2: the final message ─────────────────────────────────────────────────


def test_footer_is_applied_before_the_check_M15_C2(db: Session) -> None:
    lead = _lead(db)
    message = _message(db, lead)
    assert lead.draft_pitch_text and "Unsubscribe" not in lead.draft_pitch_text
    assert message.body.startswith(lead.draft_pitch_text)
    assert message.unsubscribe_url in message.body
    assert get_config().company.sender.postal_address in message.body
    results = {r.rule_id: r for r in compliance.check(db, message, "CA")}
    for rule in ("ca-sender-identity", "ca-unsubscribe", "ca-unsubscribe-timing"):
        assert results[rule].passed, results[rule].reason


def test_unsubscribe_url_is_signed_M15_C2() -> None:
    url = compliance.unsubscribe_url(TO)
    assert url.startswith("https://api.harborline.example/unsubscribe?token=")
    token = parse_qs(urlsplit(url).query)["token"][0]
    assert compliance.verify_token(token) == TO
    assert compliance.verify_token(token[:-2] + "xx") is None
    assert compliance.verify_token("nonsense") is None


def test_missing_secret_outside_fakes_is_a_config_error_M15_C2(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from consultancy.loader import ConfigError

    monkeypatch.delenv("UNSUBSCRIBE_SECRET")
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    with pytest.raises(ConfigError, match="UNSUBSCRIBE_SECRET"):
        compliance.unsubscribe_url(TO)


# ── M15-C3: regions ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("country", "region"), [("DE", "EU"), ("CA", "CA"), ("BR", None), (None, None), ("ca", "CA")]
)
def test_resolve_region_M15_C3(country: str | None, region: str | None) -> None:
    assert compliance.resolve_region(country) == region


# ── M15-C4: which rules apply ─────────────────────────────────────────────────


def _regions(sender: str, recipient: str | None) -> set[str]:
    config = get_config()
    return {
        region
        for region, _ in compliance.rules_for(
            compliance.resolve_region(sender), compliance.resolve_region(recipient)
        )
    } & set(config.compliance.regions)


@pytest.mark.parametrize(
    ("sender", "recipient", "expected"),
    [
        ("CA", "US", {"CA", "US"}),
        ("CA", "DE", {"CA", "EU"}),
        ("US", None, {"CA", "US", "EU"}),
        ("US", "BR", {"CA", "US", "EU"}),
        ("CA", "CA", {"CA"}),
    ],
)
def test_rule_set_by_region_M15_C4(sender: str, recipient: str | None, expected: set[str]) -> None:
    assert _regions(sender, recipient) == expected


def test_check_uses_sender_and_recipient_regions_M15_C4(db: Session) -> None:
    lead = _lead(db, country="DE")
    regions = {r.region for r in compliance.check(db, _message(db, lead), "DE")}
    assert regions == {"CA", "EU", compliance.ALL_REGIONS}


# ── M15-C5: each rule type ────────────────────────────────────────────────────


def _rule(results: list[compliance.RuleResult], rule_id: str) -> compliance.RuleResult:
    return next(r for r in results if r.rule_id == rule_id)


def test_sender_identity_pass_and_fail_M15_C5(db: Session) -> None:
    lead = _lead(db)
    good = _message(db, lead)
    assert _rule(compliance.check(db, good, "CA"), "ca-sender-identity").passed
    bad = compliance.FinalMessage(TO, "S", "Just a body", "", good.unsubscribe_url)
    result = _rule(compliance.check(db, bad, "CA"), "ca-sender-identity")
    assert not result.passed and "postal address" in result.reason


def test_unsubscribe_link_pass_and_fail_M15_C5(db: Session) -> None:
    lead = _lead(db)
    good = _message(db, lead)
    assert _rule(compliance.check(db, good, "CA"), "ca-unsubscribe").passed
    body = good.body.replace(good.unsubscribe_url, "")
    bad = compliance.FinalMessage(TO, "S", body, "", good.unsubscribe_url)
    assert not _rule(compliance.check(db, bad, "CA"), "ca-unsubscribe").passed


def test_footer_text_pass_and_fail_M15_C5(db: Session) -> None:
    lead = _lead(db)
    good = _message(db, lead)
    assert _rule(compliance.check(db, good, "CA"), "ca-unsubscribe-timing").passed
    body = good.body.replace("within 10 business days", "soon")
    bad = compliance.FinalMessage(TO, "S", body, "", good.unsubscribe_url)
    result = _rule(compliance.check(db, bad, "CA"), "ca-unsubscribe-timing")
    assert not result.passed and "within 10 business days" in result.reason


@pytest.mark.parametrize(("email", "domain"), [(TO, None), (None, "northwind.example")])
def test_suppression_pass_and_fail_M15_C5(
    db: Session, email: str | None, domain: str | None
) -> None:
    lead = _lead(db)
    message = _message(db, lead)
    assert _rule(compliance.check(db, message, "CA"), "ca-suppression").passed
    compliance.suppress(db, email, domain, "manual", "test")
    db.commit()
    results = compliance.check(db, message, "CA")
    assert not _rule(results, "ca-suppression").passed
    assert not _rule(results, compliance.BUILTIN_SUPPRESSION).passed


def test_daily_send_cap_pass_and_fail_M15_C5(db: Session) -> None:
    lead = _lead(db, country="DE")
    message = _message(db, lead)
    assert _rule(compliance.check(db, message, "DE"), "eu-daily-cap").passed
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add_all(
        models.Outreach(
            lead_id=lead.id,
            draft_text="Earlier email",
            outreach_status=models.OutreachStatus.SENT,
            sent_at=now,
        )
        for _ in range(25)
    )
    db.commit()
    result = _rule(compliance.check(db, message, "DE"), "eu-daily-cap")
    assert not result.passed and "25" in result.reason


def test_forbidden_phrases_pass_and_fail_M15_C5(db: Session) -> None:
    lead = _lead(db, country="US")
    assert _rule(compliance.check(db, _message(db, lead), "US"), "us-no-deceptive-subjects").passed
    bad = _message(db, lead, subject="re: our call")
    result = _rule(compliance.check(db, bad, "US"), "us-no-deceptive-subjects")
    assert not result.passed and "RE:" in result.reason


# ── M15-C6: the preview endpoint ──────────────────────────────────────────────


def test_compliance_check_endpoint_M15_C6(client: TestClient, db: Session) -> None:
    lead = _lead(db)
    response = client.post(
        f"/outreach/leads/{lead.id}/compliance-check", json={"to_email": TO, "subject": "Hello"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert "Unsubscribe" in body["final_message"]["body"]
    assert body["passed"] is True
    assert {r["rule_id"] for r in body["results"]} >= {"ca-sender-identity", "ca-unsubscribe"}
    assert set(body["results"][0]) == {"rule_id", "region", "passed", "reason"}
    assert db.execute(select(models.ComplianceAudit)).first() is None, "a preview is not audited"


# ── M15-C7: sending ───────────────────────────────────────────────────────────


def _sent_text(index: int) -> str:
    """The plain-text body of a message the fake SMTP server received, decoded."""
    from email import message_from_string

    message = message_from_string(str(fake_smtp.sent[index]["message"]))
    for part in message.walk():
        if part.get_content_type() == "text/plain":
            payload = part.get_payload(decode=True)
            assert isinstance(payload, bytes)
            return payload.decode(part.get_content_charset() or "utf-8")
    raise AssertionError("no text part")


def _audit(db: Session, lead_id: int) -> list[models.ComplianceAudit]:
    return list(
        db.execute(select(models.ComplianceAudit).where(models.ComplianceAudit.lead_id == lead_id))
        .scalars()
        .all()
    )


def _event_types(db: Session, lead_id: int) -> list[str]:
    rows = db.execute(select(models.LeadEvent).where(models.LeadEvent.lead_id == lead_id)).scalars()
    return [r.type for r in rows]


def test_blocked_send_M15_C7(client: TestClient, db: Session) -> None:
    lead = _lead(db, country="US")
    response = _send(client, lead.id, subject="FWD: pick accuracy")
    assert response.status_code == 409
    assert [f["rule_id"] for f in response.json()["failed"]] == ["us-no-deceptive-subjects"]
    assert fake_smtp.sent == []
    db.refresh(lead)
    assert lead.status is LeadStatus.APPROVED
    rows = _audit(db, lead.id)
    assert len(rows) == len(compliance.check(db, _message(db, lead), "US"))
    assert {r.rule_id for r in rows if not r.passed} == {"us-no-deceptive-subjects"}
    assert _event_types(db, lead.id) == ["compliance_check"]


def test_passed_send_M15_C7(client: TestClient, db: Session) -> None:
    lead = _lead(db)
    response = _send(client, lead.id)
    assert response.status_code == 200, response.text
    assert len(fake_smtp.sent) == 1
    sent = _sent_text(0)
    assert "Unsubscribe" in sent and "within 10 business days" in sent, "the final text was sent"
    db.refresh(lead)
    assert lead.status is LeadStatus.SENT
    rows = _audit(db, lead.id)
    assert rows and all(r.passed for r in rows) and len({r.outreach_id for r in rows}) == 1
    assert rows[0].outreach_id is not None
    assert _event_types(db, lead.id) == ["compliance_check", "status_change"]


def test_smtp_failure_keeps_the_lead_approved_M15_C7(client: TestClient, db: Session) -> None:
    lead = _lead(db)
    fake_smtp.fail_with = "connection refused"
    response = _send(client, lead.id)
    assert response.status_code == 502
    db.refresh(lead)
    assert lead.status is LeadStatus.APPROVED
    assert _event_types(db, lead.id) == ["compliance_check", "send_failed"]
    assert all(r.outreach_id is None for r in _audit(db, lead.id))


def test_a_draft_lead_is_never_checked_or_sent_M15_C7(client: TestClient, db: Session) -> None:
    lead = _lead(db, status=LeadStatus.DRAFT)
    assert _send(client, lead.id).status_code == 409
    assert fake_smtp.sent == [] and _audit(db, lead.id) == []


# ── M15-C8: unsubscribe and the suppression list ──────────────────────────────


def test_unsubscribe_link_suppresses_the_address_M15_C8(client: TestClient, db: Session) -> None:
    lead = _lead(db)
    token = parse_qs(urlsplit(compliance.unsubscribe_url(TO)).query)["token"][0]
    response = client.get("/unsubscribe", params={"token": token}, headers={"Authorization": ""})
    assert response.status_code == 200
    assert "unsubscribed" in response.text
    assert not _rule(compliance.check(db, _message(db, lead), "CA"), "ca-suppression").passed
    assert _send(client, lead.id).status_code == 409
    assert fake_smtp.sent == []


def test_bad_token_is_400_M15_C8(client: TestClient) -> None:
    assert client.get("/unsubscribe", params={"token": "bad.token"}).status_code == 400


def test_unsubscribe_needs_no_api_token_M15_C8() -> None:
    import auth

    assert ("GET", "/unsubscribe") in auth.EXEMPT


def test_manage_the_suppression_list_M15_C8(client: TestClient) -> None:
    created = client.post("/suppressions/", json={"domain": "Rival.example", "reason": "Asked"})
    assert created.status_code == 201
    assert created.json()["domain"] == "rival.example"
    assert (
        client.post(
            "/suppressions/", json={"email": "x@y.example", "domain": "y.example"}
        ).status_code
        == 422
    )
    listed = client.get("/suppressions/").json()
    assert [row["domain"] for row in listed] == ["rival.example"]
    assert client.delete(f"/suppressions/{created.json()['id']}").status_code == 204
    assert client.get("/suppressions/").json() == []


# ── M15-C9: the same message under two configs ────────────────────────────────


def test_same_message_passes_us_only_and_fails_with_ca_rules_M15_C9(
    db: Session, config_override
) -> None:  # type: ignore[no-untyped-def]
    demo = get_config()
    acme = config_override("acme_legal_ops")
    url = compliance.unsubscribe_url(TO)
    # One message that names both senders and has a working link, but no CASL timing notice.
    body = (
        f"Hello.\n\n--\n{demo.company.name}, {demo.company.sender.postal_address}. "
        f"{acme.company.name}, {acme.company.sender.postal_address}. Unsubscribe: {url}"
    )
    message = compliance.FinalMessage(TO, "Hello", body, "", url)
    mark_verified(db, TO)

    acme_results = compliance.check(db, message, "US", acme)
    assert _failed(acme_results) == set(), [r for r in acme_results if not r.passed]

    demo_results = compliance.check(db, message, "US", demo)
    assert _failed(demo_results) == {"ca-unsubscribe-timing"}
    assert "ca-unsubscribe-timing" not in {
        rule.id for region in acme.compliance.regions.values() for rule in region.rules
    }
