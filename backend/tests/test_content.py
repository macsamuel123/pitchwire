"""The content calendar (M24): drafting, review, banned phrases, topics and the schedule."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from fakes.llm import fake_llm
from services import budget, content
from services.budget import utcnow

TOPICS = get_config().company.content.topics


@pytest.fixture
def without_plan_approval(monkeypatch: pytest.MonkeyPatch) -> None:
    """The M24 schedule (a draft on the next topic when due), as with require_plan_approval off."""
    real = content.settings
    monkeypatch.setattr(
        content, "settings", lambda: real().model_copy(update={"require_plan_approval": False})
    )


def _draft(client: TestClient, topic: str | None = None) -> dict:  # type: ignore[type-arg]
    response = client.post("/content/draft", json={"topic": topic})
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_m24_c1_the_calendar_shows_config_settings_and_posts(
    client: TestClient, without_plan_approval: None
) -> None:
    body = client.get("/content/").json()
    assert body["enabled"] is True
    assert body["cadence_days"] == 7
    assert body["topics"] == list(TOPICS)
    assert body["posts"] == []
    assert body["next_due_at"] is not None  # nothing yet: due now


def test_m24_c2_a_draft_is_parsed_stored_as_draft_and_priced(
    client: TestClient, db: Session
) -> None:
    post = _draft(client)
    assert post["status"] == "draft"
    assert post["title"] == "A fake post about the topic"
    assert post["slug"] == "a-fake-post-about-the-topic"
    assert post["summary"] == "Fake summary in one sentence."
    assert post["body_markdown"].startswith("A fake opening paragraph.")
    assert post["topic"] == TOPICS[0]
    usage = db.query(models.LlmUsage).filter(models.LlmUsage.feature == "content_blog").all()
    assert len(usage) == 1
    prompt = [c for c in fake_llm.calls if c["feature"] == "content_blog"][-1]["prompt"]
    assert TOPICS[0] in prompt and get_config().company.name in prompt


def test_m24_c2_topics_rotate_least_recently_used_first(client: TestClient) -> None:
    seen = [_draft(client)["topic"] for _ in range(len(TOPICS) + 1)]
    assert seen[: len(TOPICS)] == list(TOPICS)
    assert seen[-1] == TOPICS[0]


def test_m24_c2_a_chosen_topic_is_used_and_slugs_stay_unique(client: TestClient) -> None:
    first = _draft(client, TOPICS[2])
    second = _draft(client, TOPICS[2])
    assert first["topic"] == second["topic"] == TOPICS[2]
    assert first["slug"] != second["slug"]
    assert second["slug"] == f"{first['slug']}-2"


def test_m24_c3_a_badly_formatted_reply_is_a_502_and_stores_nothing(
    client: TestClient, db: Session
) -> None:
    fake_llm.overrides["content_blog"] = "Here is your blog post! It is great."
    response = client.post("/content/draft", json={})
    assert response.status_code == 502
    assert db.query(models.ContentPost).count() == 0


def test_m24_c4_approve_and_reject_only_from_draft(client: TestClient) -> None:
    post = _draft(client)
    assert client.post(f"/content/{post['id']}/approve").json()["status"] == "approved"
    assert client.post(f"/content/{post['id']}/approve").status_code == 409
    assert client.post(f"/content/{post['id']}/reject").status_code == 409
    other = _draft(client)
    assert client.post(f"/content/{other['id']}/reject").json()["status"] == "rejected"
    assert client.post(f"/content/{other['id']}/approve").status_code == 409


def test_m24_c4_editing_an_approved_post_sends_it_back_to_review(client: TestClient) -> None:
    post = _draft(client)
    client.post(f"/content/{post['id']}/approve")
    edit = {"title": "A new title", "summary": "New.", "body_markdown": "New body."}
    updated = client.put(f"/content/{post['id']}", json=edit).json()
    assert updated["status"] == "draft"
    assert updated["reviewed_at"] is None
    assert updated["slug"] == "a-new-title"
    # Saving the same text again changes nothing.
    again = client.put(f"/content/{post['id']}", json=edit).json()
    assert again["updated_at"] == updated["updated_at"]


def test_m24_c4_edits_need_every_field_and_rejected_posts_are_locked(client: TestClient) -> None:
    post = _draft(client)
    blank = {"title": " ", "summary": "x", "body_markdown": "x"}
    assert client.put(f"/content/{post['id']}", json=blank).status_code == 422
    client.post(f"/content/{post['id']}/reject")
    ok = {"title": "t", "summary": "s", "body_markdown": "b"}
    assert client.put(f"/content/{post['id']}", json=ok).status_code == 409
    assert client.put("/content/9999", json=ok).status_code == 404


def test_m24_c5_banned_strings_block_approval_until_removed(client: TestClient) -> None:
    banned = get_config().company.banned_strings[0]
    fake_llm.overrides["content_blog"] = (
        f"TITLE: A post\nSUMMARY: Short.\n---\nWe used to work with {banned.upper()} on this."
    )
    post = _draft(client)
    assert post["warnings"] == [banned]
    response = client.post(f"/content/{post['id']}/approve")
    assert response.status_code == 409
    assert banned in response.json()["detail"]
    fixed = client.put(
        f"/content/{post['id']}",
        json={"title": "A post", "summary": "Short.", "body_markdown": "Clean body."},
    ).json()
    assert fixed["warnings"] == []
    assert client.post(f"/content/{post['id']}/approve").json()["status"] == "approved"


def test_m24_c6_the_schedule_drafts_only_when_due(db: Session, without_plan_approval: None) -> None:
    with budget.run_scope("cron:content"):
        first = content.run(db)
        assert first is not None
        assert content.run(db) is None  # the next one is a week away
        later = utcnow() + timedelta(days=8)
        assert content.run(db, now=later) is not None


def test_m24_c6_a_rejected_post_does_not_count_toward_the_cadence(
    db: Session, without_plan_approval: None
) -> None:
    with budget.run_scope("cron:content"):
        post = content.run(db)
        assert post is not None
        content.reject(db, post)
        assert content.run(db) is not None  # the rejected one doesn't hold the calendar


def test_m24_c7_content_off_means_no_drafts_and_no_schedule(
    client: TestClient, db: Session, config_override
) -> None:  # type: ignore[no-untyped-def]
    config_override("acme_legal_ops")
    assert client.get("/content/").json()["enabled"] is False
    assert client.post("/content/draft", json={}).status_code == 409
    assert content.next_due_at(db) is None
    with budget.run_scope("cron:content"):
        assert content.run(db) is None
    assert not [c for c in fake_llm.calls if c["feature"] == "content_blog"]
