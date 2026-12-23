"""Buying signals beyond job postings, and the signal feed (M49)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
from fakes.http import fake_calls
from services import buying_signals
from services.buying_signals import Event


@pytest.fixture
def keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SERPAPI_KEY", "test-serpapi")
    monkeypatch.setenv("THEIRSTACK_KEY", "test-theirstack")


def _event(company: str, kind: str = "funding", days_ago: int = 0, ref: str = "x") -> Event:
    return Event(
        company=company,
        kind=kind,
        headline=f"{kind} at {company}",
        summary="A test event.",
        source="test",
        url=f"https://news.example/{ref}",
        occurred_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
        ref=ref,
    )


def _lead(db: Session, company: str) -> models.Lead:
    lead = models.Lead(company_name=company, job_title="Analyst", source="manual", status="DRAFT")
    db.add(lead)
    db.commit()
    return lead


def test_m49_c2_one_check_reads_every_source_into_signals(
    client: TestClient, db: Session, keys: None
) -> None:
    fake_calls.clear()
    result = client.post("/signals/refresh").json()
    assert result["skipped_sources"] == []
    kinds = {s.kind: s for s in db.query(models.CompanySignal).all()}
    assert set(kinds) == {"funding", "leadership_hire", "tech_adoption", "public_tender"}
    funding = kinds["funding"]
    assert funding.company_name == "Northwind Cold Chain Example Inc"  # CIK stripped
    assert funding.headline == "Filed to raise $6,000,000 (SEC Form D)"
    assert funding.source == "sec_edgar" and funding.status == "new"
    assert kinds["leadership_hire"].company_name == "Lakeshore Beverage Example"
    assert kinds["tech_adoption"].company_domain == "cascadeparts.example"
    assert result["found"] == 5 and result["new"] == 5  # 3 company events and 2 tenders
    # Every call went through paid_api (counted), including the SEC's.
    assert {c["provider"] for c in fake_calls} >= {"sec_edgar", "serpapi", "theirstack"}
    usage = db.query(models.ApiUsage).filter(models.ApiUsage.provider == "sec_edgar").count()
    assert usage == 2  # the search and the filing's document


def test_m49_c1_checking_twice_stores_each_event_once(
    client: TestClient, db: Session, keys: None
) -> None:
    client.post("/signals/refresh")
    again = client.post("/signals/refresh").json()
    assert again["found"] == 5 and again["new"] == 0
    assert db.query(models.CompanySignal).count() == 5


def test_m49_c2_a_source_without_its_key_is_skipped_not_an_error(
    client: TestClient, db: Session
) -> None:
    result = client.post("/signals/refresh").json()
    assert "serpapi_news (no SerpApi key)" in result["skipped_sources"]
    assert "theirstack (no TheirStack key)" in result["skipped_sources"]
    kinds = sorted(s.kind for s in db.query(models.CompanySignal))
    assert kinds == ["funding", "public_tender", "public_tender"]  # tenders need no key


def test_m49_c2_the_sec_needs_a_contact_in_its_user_agent(
    client: TestClient, keys: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = buying_signals.settings().model_copy(update={"sec_user_agent": "no contact here"})
    monkeypatch.setattr(buying_signals, "settings", lambda: cfg)
    result = client.post("/signals/refresh").json()
    assert "sec_edgar (sec_user_agent needs a contact email)" in result["skipped_sources"]


def test_m49_c2_news_text_reaches_the_model_as_data(client: TestClient, keys: None) -> None:
    from fakes.llm import fake_llm

    client.post("/signals/refresh")
    [call] = [c for c in fake_llm.calls if c["feature"] == "signal_extract"]
    assert "<<<DATA" in call["prompt"] and "Lakeshore Beverage Example" in call["prompt"]


def test_m49_c3_a_signal_fades_with_its_half_life() -> None:
    now = datetime.now(timezone.utc)
    assert buying_signals.decayed(60, now, 30, now) == 60
    assert buying_signals.decayed(60, now - timedelta(days=30), 30, now) == 30
    assert buying_signals.decayed(60, now - timedelta(days=60), 30, now) == 15


def test_m49_c3_stacked_signals_make_a_company_warmer(client: TestClient, db: Session) -> None:
    stacked, single = _lead(db, "Stacked Example Co"), _lead(db, "Single Example Co")
    buying_signals.record(db, _event("Stacked Example Co", "funding", ref="a"))
    buying_signals.record(db, _event("Stacked Example Co", "leadership_hire", ref="b"))
    buying_signals.record(db, _event("Single Example Co", "company_news", days_ago=30, ref="c"))
    items = {i["id"]: i for i in client.get("/leads/").json()["items"]}
    assert items[stacked.id]["warmth"] == 100  # 60 + 50, capped
    assert items[stacked.id]["signal_count"] == 2
    assert set(items[stacked.id]["signal_kinds"]) == {"funding", "leadership_hire"}
    assert items[single.id]["warmth"] in (17, 18)  # 35 halved after 30 days
    assert client.get(f"/leads/{stacked.id}").json()["warmth"] == 100
    signals = client.get(f"/signals/lead/{stacked.id}").json()
    assert [s["kind"] for s in signals] == ["leadership_hire", "funding"]  # newest first


def test_m49_c4_the_feed_lists_new_signals_and_filters_them(
    client: TestClient, db: Session
) -> None:
    buying_signals.record(db, _event("Feed Example A", "funding", days_ago=2, ref="a"))
    buying_signals.record(db, _event("Feed Example B", "company_news", days_ago=1, ref="b"))
    feed = client.get("/signals/?status=new").json()
    assert [s["company_name"] for s in feed] == ["Feed Example B", "Feed Example A"]
    assert [s["company_name"] for s in client.get("/signals/?kind=funding").json()] == [
        "Feed Example A"
    ]
    assert client.get("/signals/?kind=bogus").status_code == 422


def test_m49_c4_adding_a_signal_makes_a_lead_that_runs_the_pipeline(
    client: TestClient, db: Session
) -> None:
    first = buying_signals.record(db, _event("Pipeline Example Co", "funding", ref="a"))
    second = buying_signals.record(db, _event("Pipeline Example Co", "leadership_hire", ref="b"))
    assert first and second
    res = client.post(f"/signals/{first.id}/lead")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "in_pipeline" and body["lead_id"]
    lead = db.get(models.Lead, body["lead_id"])
    assert lead is not None
    assert lead.source == "funding" and lead.status.value == "DRAFT"
    assert "Buying signals:" in (lead.raw_jd or "") and "leadership hire" in (lead.raw_jd or "")
    db.refresh(second)
    assert second.lead_id == lead.id and second.status == "in_pipeline"
    stages = {s["stage"]: s["status"] for s in client.get(f"/leads/{lead.id}").json()["stages"]}
    assert stages["noise_gate"] == "done" and stages["pitch"] in ("done", "skipped", "failed")
    # Adding again links the same lead instead of making another.
    again = client.post(f"/signals/{second.id}/lead").json()
    assert again["lead_id"] == lead.id
    assert (
        db.query(models.Lead).filter(models.Lead.company_name == "Pipeline Example Co").count() == 1
    )


def test_m49_c4_a_company_the_noise_gate_refuses_is_not_added(
    client: TestClient, db: Session
) -> None:
    row = buying_signals.record(db, _event("Example Talent Partners", "funding"))
    assert row is not None
    res = client.post(f"/signals/{row.id}/lead")
    assert res.status_code == 409
    assert db.query(models.Lead).count() == 0


def test_m49_c4_dismissing_hides_a_signal_from_new(client: TestClient, db: Session) -> None:
    row = buying_signals.record(db, _event("Dismiss Example Co"))
    assert row is not None
    assert client.post(f"/signals/{row.id}/dismiss").json()["status"] == "dismissed"
    assert client.get("/signals/?status=new").json() == []
    assert client.post("/signals/999/dismiss").status_code == 404


def test_m49_c1_a_new_job_posting_lead_is_a_signal_and_adopts_earlier_ones(db: Session) -> None:
    earlier = buying_signals.record(db, _event("Hiring Example Co", "funding"))
    assert earlier is not None and earlier.lead_id is None
    lead = _lead(db, "Hiring Example Co")
    buying_signals.record_job_posting(db, lead)
    db.refresh(earlier)
    assert earlier.lead_id == lead.id and earlier.status == "in_pipeline"
    kinds = [s.kind for s in db.query(models.CompanySignal).order_by(models.CompanySignal.id)]
    assert kinds == ["funding", "job_posting"]


def test_m49_c1_signals_belong_to_their_workspace(client: TestClient, db: Session) -> None:
    buying_signals.record(db, _event("Private Example Co"))
    other = models.Workspace(name="Other Co", created_at=datetime.now(timezone.utc))
    db.add(other)
    db.commit()
    assert client.get("/signals/", headers={"x-workspace-id": str(other.id)}).json() == []
