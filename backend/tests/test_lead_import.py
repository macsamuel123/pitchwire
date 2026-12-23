"""M20: leads from a CSV list, and email verification before any send."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import respx
from conftest import mark_verified
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from consultancy import loader
from fakes.http import fake_calls
from fakes.smtp import fake_smtp
from services import budget, compliance, email_verifier, lead_import
from services.errors import ProviderError

HEADER = "company_name,company_domain,contact_name,contact_email,contact_title,country,notes\n"


def _upload(client: TestClient, text: str):  # type: ignore[no-untyped-def]
    return client.post("/leads/import", files={"file": ("leads.csv", text.encode(), "text/csv")})


def _leads(db: Session) -> list[models.Lead]:
    db.expire_all()
    return list(db.execute(select(models.Lead).order_by(models.Lead.id)).scalars())


def _stages(db: Session, lead_id: int) -> dict[str, str]:
    rows = db.execute(select(models.LeadStage).where(models.LeadStage.lead_id == lead_id))
    return {row.stage: row.status for row in rows.scalars()}


@pytest.fixture
def hunter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HUNTER_API_KEY", "test-hunter")


# ── M20-C1: the import endpoint ───────────────────────────────────────────────


def test_good_rows_import_and_bad_rows_are_rejected_with_reasons_M20_C1(
    client: TestClient, db: Session
) -> None:
    text = HEADER + (
        "Lionsgate Patrol,lionsgate.example,Jordan Lee,jordan@lionsgate.example,Ops Manager,CA,\n"
        "Harbourview Security,https://www.Harbourview.example/about,,,,,\n"
        ",nameless.example,,,,,\n"
        "No Domain Co,,,,,,\n"
        "Bad Domain,not a domain,,,,,\n"
        "Bad Email,bad-email.example,Sam,sam-at-bad-email,,,\n"
    )
    body = _upload(client, text).json()
    assert body["created"] == 2
    assert body["skipped_duplicates"] == 0
    assert body["rejected"] == [
        {"row": 4, "reason": "company_name is required"},
        {"row": 5, "reason": "company_domain is required"},
        {"row": 6, "reason": "Not a domain: not a domain"},
        {"row": 7, "reason": "Not an email address: sam-at-bad-email"},
    ]
    assert body["run_id"] is not None
    leads = _leads(db)
    assert [lead.company_domain for lead in leads] == ["lionsgate.example", "harbourview.example"]


def test_a_file_over_500_rows_is_refused_M20_C1(client: TestClient, db: Session) -> None:
    rows = "".join(f"Company {i},company{i}.example,,,,,\n" for i in range(501))
    response = _upload(client, HEADER + rows)
    assert response.status_code == 422
    assert "500" in response.json()["detail"]
    assert _leads(db) == []


def test_missing_required_columns_are_refused_M20_C1(client: TestClient) -> None:
    response = _upload(client, "company_name,contact_email\nAcme,a@acme.example\n")
    assert response.status_code == 422
    assert "company_domain" in response.json()["detail"]


def test_import_needs_the_api_token_M20_C1(db: Session) -> None:
    from fastapi.testclient import TestClient as Raw

    from main import app

    response = Raw(app).post("/leads/import", files={"file": ("a.csv", HEADER.encode())})
    assert response.status_code == 401


# ── M20-C2: source, noise gate, pipeline and duplicates ───────────────────────


def test_imported_leads_run_the_pipeline_from_scoring_M20_C2(
    client: TestClient, db: Session, hunter: None
) -> None:
    _upload(client, HEADER + "Lionsgate Patrol,lionsgate.example,,,,,24/7 sites\n")
    (lead,) = _leads(db)
    assert lead.source == "import"
    assert lead.status is models.LeadStatus.DRAFT
    assert lead.raw_jd == "24/7 sites"
    stages = _stages(db, lead.id)
    assert stages["search"] == "skipped"
    assert stages["noise_gate"] == "done"
    assert stages["scoring"] == "done"  # the background task ran after the response
    assert stages["pitch"] in ("done", "failed")
    run = db.execute(select(models.Run).where(models.Run.name == "api:leads_import")).scalar_one()
    assert run.status == "completed"


def test_excluded_competitor_and_blacklisted_companies_are_rejected_M20_C2(
    client: TestClient, db: Session
) -> None:
    client.post("/blacklist/", json={"name": "blocked.example", "type": "domain"})
    text = HEADER + (
        "Harborline Analytics,harborline.example,,,,,\n"
        "Example Logistics Consulting,elc.example,,,,,\n"
        "Fine Company,blocked.example,,,,,\n"
    )
    body = _upload(client, text).json()
    assert body["created"] == 0
    reasons = [r["reason"] for r in body["rejected"]]
    assert reasons[0].startswith("Excluded company")
    assert reasons[1].startswith("Competitor")
    assert reasons[2] == "Matched blacklist domain: 'blocked.example'"
    assert body["run_id"] is None


def test_importing_the_same_file_twice_creates_nothing_new_M20_C2(
    client: TestClient, db: Session
) -> None:
    text = (
        HEADER + "Lionsgate Patrol,lionsgate.example,,,,,\nHarbourview,harbourview.example,,,,,\n"
    )
    first = _upload(client, text).json()
    second = _upload(client, text).json()
    assert (first["created"], first["skipped_duplicates"]) == (2, 0)
    assert (second["created"], second["skipped_duplicates"]) == (0, 2)
    assert second["run_id"] is None
    assert len(_leads(db)) == 2


def test_a_domain_twice_in_one_file_is_one_lead_M20_C2(client: TestClient, db: Session) -> None:
    text = (
        HEADER
        + "Lionsgate,lionsgate.example,,,,,\nLionsgate Patrol Ltd,www.lionsgate.example,,,,,\n"
    )
    body = _upload(client, text).json()
    assert (body["created"], body["skipped_duplicates"]) == (1, 1)


def test_a_company_already_found_by_search_is_a_duplicate_M20_C2(
    client: TestClient, db: Session
) -> None:
    db.add(
        models.Lead(company_name="Lionsgate", job_title="Guard", company_domain="lionsgate.example")
    )
    db.commit()
    body = _upload(client, HEADER + "Lionsgate Patrol,lionsgate.example,,,,,\n").json()
    assert (body["created"], body["skipped_duplicates"]) == (0, 1)


def test_a_provided_contact_skips_the_lookup_and_is_verified_M20_C2(
    client: TestClient, db: Session, hunter: None
) -> None:
    _upload(
        client, HEADER + "Lionsgate,lionsgate.example,Jordan Lee,Jordan@Lionsgate.example,Ops,CA,\n"
    )
    (lead,) = _leads(db)
    assert lead.contact_email == "jordan@lionsgate.example"
    contact = db.execute(select(models.ContactIntel)).scalar_one()
    assert (contact.source, contact.first_name, contact.last_name, contact.country) == (
        "import",
        "Jordan",
        "Lee",
        "CA",
    )
    assert _stages(db, lead.id)["contact"] == "done"
    hunter_calls = [c for c in fake_calls if c["provider"] == "hunter"]
    assert len(hunter_calls) == 1 and "email-verifier" in hunter_calls[0]["url"]
    assert email_verifier.latest(db, "jordan@lionsgate.example").status == "valid"  # type: ignore[union-attr]


# ── M20-C3: the verifier ──────────────────────────────────────────────────────


def _verify(db: Session, email: str, **kw):  # type: ignore[no-untyped-def]
    with budget.run_scope("api:test"):
        return asyncio.run(email_verifier.verify(db, email, **kw))


@respx.mock
@pytest.mark.parametrize(
    ("hunter_status", "ours"),
    [
        ("valid", "valid"),
        ("webmail", "valid"),
        ("accept_all", "accept_all"),
        ("invalid", "invalid"),
        ("disposable", "invalid"),
        ("unknown", "unknown"),
        ("something_new", "unknown"),
    ],
)
def test_provider_statuses_map_to_ours_M20_C3(
    db: Session, monkeypatch: pytest.MonkeyPatch, hunter: None, hunter_status: str, ours: str
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    route = respx.get(url__startswith=email_verifier.URL).mock(
        return_value=httpx.Response(200, json={"data": {"status": hunter_status}})
    )
    row = _verify(db, "a@acme.example")
    assert row.status == ours
    assert route.call_count == 1
    assert db.execute(select(models.ApiUsage)).scalar_one().provider == "hunter"


@respx.mock
def test_a_fresh_answer_is_reused_with_no_call_M20_C3(
    db: Session, monkeypatch: pytest.MonkeyPatch, hunter: None
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    route = respx.get(url__startswith=email_verifier.URL).mock(
        return_value=httpx.Response(200, json={"data": {"status": "valid"}})
    )
    _verify(db, "a@acme.example")
    _verify(db, "A@Acme.example ")
    assert route.call_count == 1

    row = email_verifier.latest(db, "a@acme.example")
    assert row is not None
    row.verified_at = datetime.now(timezone.utc) - timedelta(days=31)
    db.commit()
    _verify(db, "a@acme.example")
    assert route.call_count == 2, "an answer older than 30 days is checked again"

    _verify(db, "a@acme.example", force=True)
    assert route.call_count == 3, "force (the Verify button) always checks"


@respx.mock
def test_unknown_is_never_reused_M20_C3(
    db: Session, monkeypatch: pytest.MonkeyPatch, hunter: None
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    route = respx.get(url__startswith=email_verifier.URL).mock(
        return_value=httpx.Response(202, json={})
    )
    assert _verify(db, "a@acme.example").status == "unknown"
    _verify(db, "a@acme.example")
    assert route.call_count == 2


@respx.mock
def test_no_key_means_unknown_and_no_call_M20_C3(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.delenv("HUNTER_API_KEY", raising=False)
    route = respx.route(host="api.hunter.io")
    assert _verify(db, "a@acme.example").status == "unknown"
    assert route.call_count == 0


@respx.mock
def test_a_disallowed_provider_means_unknown_and_no_call_M20_C3(
    db: Session, monkeypatch: pytest.MonkeyPatch, hunter: None
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    config = loader.get_config()
    allowed = config.compliance.allowed_providers.model_copy(update={"enrichment": ["apollo"]})
    patched = replace(
        config, compliance=config.compliance.model_copy(update={"allowed_providers": allowed})
    )
    monkeypatch.setattr(loader, "_cached", {1: patched})
    route = respx.route(host="api.hunter.io")
    assert _verify(db, "a@acme.example").status == "unknown"
    assert route.call_count == 0
    loader.reset_cache()


@respx.mock
def test_a_provider_error_stores_unknown_and_raises_M20_C3(
    db: Session, monkeypatch: pytest.MonkeyPatch, hunter: None
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    respx.get(url__startswith=email_verifier.URL).mock(return_value=httpx.Response(500))
    with pytest.raises(ProviderError):
        _verify(db, "a@acme.example")
    assert email_verifier.latest(db, "a@acme.example").status == "unknown"  # type: ignore[union-attr]


def test_a_malformed_address_is_invalid_with_no_call_M20_C3(db: Session, hunter: None) -> None:
    assert _verify(db, "not-an-address").status == "invalid"
    assert fake_calls == []


def test_the_verify_endpoint_checks_and_returns_the_result_M20_C3(
    client: TestClient, db: Session, hunter: None
) -> None:
    lead = models.Lead(company_name="A", job_title="B", contact_email="bounce@acme.example")
    db.add(lead)
    db.commit()
    body = client.post(f"/leads/{lead.id}/verify-email").json()
    assert body["email_verification"]["status"] == "invalid"
    assert body["email_verification"]["email"] == "bounce@acme.example"
    assert client.get(f"/leads/{lead.id}").json()["email_verification"]["status"] == "invalid"

    no_contact = models.Lead(company_name="C", job_title="D")
    db.add(no_contact)
    db.commit()
    assert client.post(f"/leads/{no_contact.id}/verify-email").status_code == 409


# ── M20-C4: the compliance rule ───────────────────────────────────────────────


@pytest.fixture
def approved(db: Session) -> models.Lead:
    lead = models.Lead(
        company_name="Lionsgate",
        job_title="Guard",
        status=models.LeadStatus.APPROVED,
        draft_pitch_text="Hello",
        contact_email="jordan@lionsgate.example",
    )
    db.add(lead)
    db.commit()
    db.add(models.ContactIntel(lead_id=lead.id, email=lead.contact_email, country="CA"))
    db.commit()
    return lead


@pytest.fixture(autouse=True)
def _signing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UNSUBSCRIBE_SECRET", "test-unsubscribe-secret-0123456789")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://api.harborline.example")


@pytest.mark.parametrize("status", [None, "unknown", "invalid", "accept_all"])
def test_an_unverified_recipient_blocks_the_send_M20_C4(
    client: TestClient, db: Session, approved: models.Lead, status: str | None
) -> None:
    if status:
        mark_verified(db, "jordan@lionsgate.example", status)
    response = client.post(
        f"/outreach/leads/{approved.id}/send-pitch",
        json={"to_email": "jordan@lionsgate.example", "subject": "Shift cover"},
    )
    assert response.status_code == 409
    failed = {r["rule_id"] for r in response.json()["failed"]}
    assert failed == {"ca-verified-email"}
    assert fake_smtp.sent == []
    db.refresh(approved)
    assert approved.status is models.LeadStatus.APPROVED


def test_a_verified_recipient_is_sent_M20_C4(
    client: TestClient, db: Session, approved: models.Lead
) -> None:
    mark_verified(db, "jordan@lionsgate.example")
    response = client.post(
        f"/outreach/leads/{approved.id}/send-pitch",
        json={"to_email": "jordan@lionsgate.example", "subject": "Shift cover"},
    )
    assert response.status_code == 200, response.text
    assert len(fake_smtp.sent) == 1


def test_a_stale_verification_blocks_the_send_M20_C4(db: Session, approved: models.Lead) -> None:
    mark_verified(db, "jordan@lionsgate.example")
    row = email_verifier.latest(db, "jordan@lionsgate.example")
    assert row is not None
    row.verified_at = datetime.now(timezone.utc) - timedelta(days=31)
    db.commit()
    message = compliance.build_final_message(approved, "jordan@lionsgate.example", "Hi", "Hello")
    results = {r.rule_id: r for r in compliance.check(db, message, "CA")}
    assert not results["ca-verified-email"].passed
    assert "over 30 days" in results["ca-verified-email"].reason


def test_verifying_a_different_address_does_not_count_M20_C4(
    db: Session, approved: models.Lead
) -> None:
    mark_verified(db, "someone-else@lionsgate.example")
    message = compliance.build_final_message(approved, "jordan@lionsgate.example", "Hi", "Hello")
    results = {r.rule_id: r for r in compliance.check(db, message, "CA")}
    assert results["ca-verified-email"].reason == "jordan@lionsgate.example has never been verified"


def test_the_rule_is_on_in_both_shipped_configs_M20_C4(config_override) -> None:  # type: ignore[no-untyped-def]
    def types(config) -> set[str]:  # type: ignore[no-untyped-def]
        return {r.type for region in config.compliance.regions.values() for r in region.rules}

    assert "require_verified_email" in types(loader.get_config())
    assert "require_verified_email" in types(config_override("acme_legal_ops"))


# ── restarts ──────────────────────────────────────────────────────────────────


def test_an_import_run_killed_by_a_restart_is_marked_interrupted_M20_C2(db: Session) -> None:
    from services import job_searcher

    run_id = budget.create_run(lead_import.RUN_NAME, status="running")
    assert job_searcher.mark_interrupted_runs(db) == 1
    db.expire_all()
    assert db.get(models.Run, run_id).status == "interrupted"  # type: ignore[union-attr]
