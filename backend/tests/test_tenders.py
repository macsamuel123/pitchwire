"""Public tenders from TED and CanadaBuys (M50)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
from fakes.http import FakeHttpClient, fake_calls
from services import buying_signals
from services.buying_signals import Event


def _tenders(db: Session) -> dict[str, models.CompanySignal]:
    rows = db.query(models.CompanySignal).filter(models.CompanySignal.kind == "public_tender")
    return {r.source: r for r in rows}


def _only_tenders(monkeypatch: pytest.MonkeyPatch, **tenders: Any) -> None:
    cfg = buying_signals.settings()
    t = cfg.tenders.model_copy(update=tenders)
    off = {k: cfg.kind(k).model_copy(update={"enabled": False}) for k in buying_signals.KINDS}
    off.pop("public_tender")
    cfg = cfg.model_copy(update={"tenders": t, **off})
    monkeypatch.setattr(buying_signals, "settings", lambda: cfg)


def test_m50_c1_one_check_reads_open_tenders_from_ted_and_canadabuys(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _only_tenders(monkeypatch)
    fake_calls.clear()
    result = client.post("/signals/refresh").json()
    assert result["found"] == 2 and result["new"] == 2
    tenders = _tenders(db)
    ted = tenders["ted"]
    assert ted.company_name == "Example Regional Health Logistics"  # English picked
    assert ted.headline == "Supply chain data platform and dashboards"
    assert ted.url == "https://ted.europa.eu/en/notice/-/detail/123456-2026"
    assert "(IE)" in ted.summary and ted.strength == 70
    assert ted.deadline is not None
    cb = tenders["canadabuys"]
    assert cb.company_name == "Example City Transit Authority"
    assert (cb.url or "").endswith("/tender-notice/cb-1-100")  # built from the reference
    # Closing times are UTC-05:00: 14:00 there is 19:00 UTC.
    assert cb.deadline is not None and buying_signals._aware(cb.deadline).hour == 19
    # Office furniture matched no keyword or code and was left out.
    assert db.query(models.CompanySignal).count() == 2
    assert {c["provider"] for c in fake_calls} == {"ted", "canadabuys"}
    assert db.query(models.ApiUsage).filter(models.ApiUsage.provider == "ted").count() == 1


def test_m50_c1_the_ted_query_uses_keywords_cpv_codes_and_countries(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _only_tenders(monkeypatch, canadabuys=False)
    sent: list[dict[str, Any]] = []
    original = FakeHttpClient.request

    async def spy(self: FakeHttpClient, method: str, url: str, **kwargs: Any) -> httpx.Response:
        if self.provider == "ted":
            sent.append(kwargs["json"])
        return await original(self, method, url, **kwargs)

    monkeypatch.setattr(FakeHttpClient, "request", spy)
    client.post("/signals/refresh")
    query = sent[0]["query"]
    assert 'FT ~ ("inventory analytics")' in query
    assert "classification-cpv IN (72316000 48000000)" in query
    assert "buyer-country IN (IRL NLD DEU)" in query
    assert "publication-date >=" in query
    assert sent[0]["scope"] == "ACTIVE" and "deadline-receipt-tender-date-lot" in sent[0]["fields"]


def test_m50_c1_a_tender_source_without_words_or_codes_is_skipped(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _only_tenders(monkeypatch, keywords=[], cpv_codes=[], unspsc_codes=[])
    result = client.post("/signals/refresh").json()
    assert "ted (no tender keywords or CPV codes)" in result["skipped_sources"]
    assert "canadabuys (no tender keywords or UNSPSC codes)" in result["skipped_sources"]
    assert result["found"] == 0


def test_m50_c1_unspsc_codes_match_without_a_keyword(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _only_tenders(monkeypatch, keywords=[], unspsc_codes=["5610"], ted=False)
    client.post("/signals/refresh")
    assert [r.headline for r in _tenders(db).values()] == ["Office furniture"]


def test_m50_c1_deadline_parsing_handles_ted_and_canadabuys_shapes() -> None:
    parse = buying_signals._parse_deadline
    assert parse("2027-01-15+01:00") == datetime(2027, 1, 15, 22, 59, 59, tzinfo=timezone.utc)
    local = parse("2027-01-15T14:00:00", buying_signals.CANADABUYS_TZ)
    assert local is not None and local.hour == 19
    assert parse("2027-01-15Z") is not None
    assert parse("") is None and parse("soon") is None


def _tender(company: str, days: int, ref: str) -> Event:
    now = datetime.now(timezone.utc)
    return Event(
        company=company,
        kind="public_tender",
        headline=f"Tender {ref}",
        summary="Open tender.",
        source="ted",
        url=f"https://tenders.example/{ref}",
        occurred_at=now,
        ref=ref,
        deadline=now + timedelta(days=days),
    )


def test_m50_c2_open_tenders_list_soonest_deadline_first(client: TestClient, db: Session) -> None:
    buying_signals.record(db, _tender("Example Port Authority", 20, "a"))
    buying_signals.record(db, _tender("Example Water Board", 3, "b"))
    buying_signals.record(db, _tender("Example Closed Buyer", -1, "c"))  # past its deadline
    dismissed = buying_signals.record(db, _tender("Example Dismissed Buyer", 5, "d"))
    assert dismissed is not None
    buying_signals.dismiss(db, dismissed.id)
    body = client.get("/signals/tenders").json()
    assert [t["company_name"] for t in body] == ["Example Water Board", "Example Port Authority"]
    assert body[0]["deadline"].startswith(
        (datetime.now(timezone.utc) + timedelta(days=3)).date().isoformat()
    )
    # The feed shows the deadline too.
    feed = client.get("/signals/", params={"kind": "public_tender"}).json()
    assert all("deadline" in s for s in feed)


def test_m50_c2_a_tender_becomes_a_lead_with_its_deadline_in_the_evidence(
    client: TestClient, db: Session
) -> None:
    row = buying_signals.record(db, _tender("Example Water Board", 9, "w"))
    assert row is not None
    added = client.post(f"/signals/{row.id}/lead").json()
    lead = db.get(models.Lead, added["lead_id"])
    assert lead is not None and lead.source == "public_tender"
    assert lead.company_name == "Example Water Board"
    closes = (datetime.now(timezone.utc) + timedelta(days=9)).date().isoformat()
    assert f"Closes {closes}." in (lead.raw_jd or "")
