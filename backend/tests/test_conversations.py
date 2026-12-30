"""M61 backend: the inbox conversation endpoints — list, detail thread, and stage."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
from services import followups


def _sent_lead(
    db: Session, company: str = "Northwind Cold Chain", **lead_fields: object
) -> models.Lead:
    lead = models.Lead(
        company_name=company,
        job_title="Warehouse Analytics Lead",
        status=models.LeadStatus.SENT,
        contact_name="Dana Okafor",
        contact_email="dana@northwind.example",
        **lead_fields,
    )
    db.add(lead)
    db.commit()
    db.add(
        models.Outreach(
            lead_id=lead.id,
            draft_text="Hi Dana, quick idea on your pick-accuracy reporting. — Fortune",
            outreach_status=models.OutreachStatus.SENT,
            step=0,
            to_email=lead.contact_email,
            sent_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=2),
        )
    )
    db.commit()
    return lead


def _reply(db: Session, lead: models.Lead, body: str = "Interested — can you send times?") -> None:
    db.add(
        models.InboxMessage(
            message_id=f"<r-{lead.id}@x>",
            from_email=lead.contact_email,
            body=body,
            received_at=datetime.now(timezone.utc),
            lead_id=lead.id,
            category="interested",
            created_at=datetime.now(timezone.utc),
        )
    )
    db.commit()


def test_m61_c1_list_shows_sent_leads_with_a_derived_stage(client: TestClient, db: Session) -> None:
    _sent_lead(db)
    res = client.get("/outreach/conversations")
    assert res.status_code == 200
    rows = res.json()
    assert len(rows) == 1
    assert rows[0]["company_name"] == "Northwind Cold Chain"
    assert rows[0]["stage"] == "sent"  # sent, no reply yet
    assert rows[0]["contact_email"] == "dana@northwind.example"


def test_m61_c1_a_lead_never_sent_is_not_a_conversation(client: TestClient, db: Session) -> None:
    db.add(models.Lead(company_name="Unsent Co", job_title="X", status=models.LeadStatus.DRAFT))
    db.commit()
    assert client.get("/outreach/conversations").json() == []


def test_m61_c2_detail_thread_interleaves_outbound_and_inbound(
    client: TestClient, db: Session
) -> None:
    lead = _sent_lead(db)
    _reply(db, lead)
    res = client.get(f"/outreach/conversations/{lead.id}")
    assert res.status_code == 200
    body = res.json()
    assert body["stage"] == "replied"  # a reply flips the derived stage
    directions = [m["direction"] for m in body["thread"]]
    assert directions == ["out", "in"]
    assert "pick-accuracy" in body["thread"][0]["body"]


def test_m61_c2_detail_404_for_a_lead_with_no_sent_email(client: TestClient, db: Session) -> None:
    db.add(models.Lead(company_name="Unsent", job_title="X", status=models.LeadStatus.DRAFT))
    db.commit()
    assert client.get("/outreach/conversations/999999").status_code == 404


def test_m61_c3_stage_can_be_set_and_overrides_the_derived_one(
    client: TestClient, db: Session
) -> None:
    lead = _sent_lead(db)
    _reply(db, lead)  # would derive "replied"
    res = client.post(f"/outreach/conversations/{lead.id}/stage", json={"stage": "meeting_booked"})
    assert res.status_code == 200
    assert res.json()["stage"] == "meeting_booked"
    # persisted and still winning over derivation on a fresh fetch
    assert client.get(f"/outreach/conversations/{lead.id}").json()["stage"] == "meeting_booked"


def test_m61_c3_an_unknown_stage_is_rejected(client: TestClient, db: Session) -> None:
    lead = _sent_lead(db)
    assert (
        client.post(f"/outreach/conversations/{lead.id}/stage", json={"stage": "nope"}).status_code
        == 422
    )


def test_m61_c4_no_reply_sequence_stop_derives_the_archived_stage(
    client: TestClient, db: Session
) -> None:
    lead = _sent_lead(db, sequence_stopped_reason=followups.NO_REPLY)
    assert client.get(f"/outreach/conversations/{lead.id}").json()["stage"] == "no_reply"
