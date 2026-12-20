"""Approving the calendar and headlines before anything is written (M27)."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from fakes.llm import fake_llm
from services import budget, content
from services.budget import utcnow

CADENCE = get_config().company.content.cadence_days


def _calls(feature: str) -> list[dict]:  # type: ignore[type-arg]
    return [c for c in fake_llm.calls if c["feature"] == feature]


def _plan(client: TestClient, count: int = 3) -> list[dict]:  # type: ignore[type-arg]
    response = client.post("/content/plan", json={"count": count})
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_m27_c1_planning_proposes_dated_slots_with_headlines(client: TestClient) -> None:
    slots = _plan(client, 3)
    today = utcnow().date()
    assert [s["due_on"] for s in slots] == [
        (today + timedelta(days=CADENCE * i)).isoformat() for i in range(3)
    ]
    assert [s["headline"] for s in slots] == [
        "Fake headline 1",
        "Fake headline 2",
        "Fake headline 3",
    ]
    assert all(s["status"] == "proposed" for s in slots)
    assert len({s["topic"] for s in slots}) == 3  # the rotation, not one topic three times
    assert len(_calls("content_plan")) == 1
    assert _calls("content_blog") == [], "planning writes no posts"
    # Planning again continues after the last planned date.
    more = _plan(client, 1)
    assert more[0]["due_on"] == (today + timedelta(days=CADENCE * 3)).isoformat()
    assert len(client.get("/content/").json()["plan"]) == 4


def test_m27_c2_a_plan_reply_with_the_wrong_shape_is_a_502(client: TestClient, db: Session) -> None:
    fake_llm.overrides["content_plan"] = '{"slots": [{"headline": "Only one"}]}'
    assert client.post("/content/plan", json={"count": 2}).status_code == 502
    assert db.query(models.ContentSlot).count() == 0


def test_m27_c3_approve_reject_and_edit(client: TestClient) -> None:
    a, b = _plan(client, 2)
    approved = client.post(f"/content/plan/{a['id']}/approve").json()
    assert approved["status"] == "approved"
    assert client.post(f"/content/plan/{a['id']}/approve").status_code == 409
    assert client.post(f"/content/plan/{b['id']}/reject").json()["status"] == "rejected"
    assert [s["id"] for s in client.get("/content/").json()["plan"]] == [a["id"]]
    new_date = (date.fromisoformat(a["due_on"]) + timedelta(days=1)).isoformat()
    edited = client.put(
        f"/content/plan/{a['id']}",
        json={"headline": "A better headline", "angle": "Sharper.", "due_on": new_date},
    ).json()
    assert edited["status"] == "proposed", "an edit needs another approval"
    assert edited["headline"] == "A better headline" and edited["due_on"] == new_date
    blank = {"headline": " ", "angle": "", "due_on": new_date}
    assert client.put(f"/content/plan/{a['id']}", json=blank).status_code == 422
    assert (
        client.put(f"/content/plan/{b['id']}", json={**blank, "headline": "x"}).status_code == 409
    )
    assert client.post("/content/plan/999/approve").status_code == 404


def test_m27_c4_only_an_approved_slot_is_written_with_its_exact_headline(
    client: TestClient,
) -> None:
    (slot,) = _plan(client, 1)
    assert client.post(f"/content/plan/{slot['id']}/write").status_code == 409
    client.post(f"/content/plan/{slot['id']}/approve")
    post = client.post(f"/content/plan/{slot['id']}/write").json()
    assert post["title"] == "Fake headline 1"  # not the model's own title
    assert post["topic"] == slot["topic"]
    prompt = str(_calls("content_blog")[-1]["prompt"])
    assert "Fake headline 1" in prompt and "A fake angle." in prompt
    (written,) = client.get("/content/").json()["plan"]
    assert written["status"] == "written" and written["post_id"] == post["id"]
    assert client.post(f"/content/plan/{slot['id']}/write").status_code == 409


def test_m27_c5_the_schedule_writes_only_approved_slots_on_their_date(db: Session) -> None:
    from services import content_plan

    with budget.run_scope("cron:content"):
        assert content.run(db) is None, "no plan: nothing is written"
        first, second = content_plan.propose(db, 2)
        assert content.run(db) is None, "proposed slots are not written"
        content_plan.review(db, second, True)
        assert content.run(db) is None, "the approved slot isn't due yet"
        later = utcnow() + timedelta(days=CADENCE + 1)
        post = content.run(db, now=later)
        assert post is not None and post.title == second.headline
        assert content.run(db, now=later) is None, "each slot is written once"
    assert first.status == "proposed"
    assert _calls("content_blog") and len(_calls("content_blog")) == 1


def test_m27_c6_next_draft_due_is_the_next_approved_slot(client: TestClient) -> None:
    assert client.get("/content/").json()["next_due_at"] is None
    slot, _ = _plan(client, 2)
    assert client.get("/content/").json()["next_due_at"] is None, "nothing approved yet"
    client.post(f"/content/plan/{slot['id']}/approve")
    assert client.get("/content/").json()["next_due_at"].startswith(slot["due_on"])
    assert client.get("/content/").json()["plan_approval"] is True


def test_m27_c7_planning_with_content_off_is_a_409(client: TestClient, config_override) -> None:  # type: ignore[no-untyped-def]
    config_override("acme_legal_ops")
    assert client.post("/content/plan", json={"count": 2}).status_code == 409
    assert _calls("content_plan") == []
