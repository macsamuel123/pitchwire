"""The content assistant (M44): a multi-turn chat with a tool-using (ReAct) agent."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
from fakes.llm import fake_llm
from services import content_agent


def _start(client: TestClient, message: str, post_id: int | None = None) -> dict:  # type: ignore[type-arg]
    res = client.post("/content/chats/", json={"message": message, "post_id": post_id})
    assert res.status_code == 200, res.text
    return res.json()  # type: ignore[no-any-return]


def _send(client: TestClient, chat_id: int, message: str, post_id: int | None = None) -> dict:  # type: ignore[type-arg]
    res = client.post(
        f"/content/chats/{chat_id}/messages", json={"message": message, "post_id": post_id}
    )
    assert res.status_code == 200, res.text
    return res.json()  # type: ignore[no-any-return]


def _agent_calls() -> list[dict]:  # type: ignore[type-arg]
    return [c for c in fake_llm.calls if c["feature"] == "content_agent"]


def test_m44_c1_a_message_runs_a_tool_saves_a_draft_and_the_chat(
    client: TestClient, db: Session
) -> None:
    chat = _start(client, "Draft a post on the next topic")
    user, reply = chat["messages"]
    assert user["role"] == "user" and user["text"] == "Draft a post on the next topic"
    assert reply["role"] == "assistant" and reply["text"].startswith("Done.")
    [step] = reply["steps"]
    assert step["tool"] == "draft_post" and step["thought"]
    assert "Saved draft #" in step["observation"]
    [post] = db.query(models.ContentPost).all()
    assert post.status == "draft"
    assert reply["refs"]["posts"] == [post.id]
    # Reason → act, then observe → reply: two agent calls, one drafting call, one run.
    features = [u.feature for u in db.query(models.LlmUsage).order_by(models.LlmUsage.id)]
    assert features.count("content_agent") == 2 and "content_blog" in features
    runs = db.query(models.Run).filter(models.Run.name == "api:content_chat").all()
    assert len(runs) == 1
    assert client.get("/content/chats/").json()[0]["title"] == "Draft a post on the next topic"


def test_m44_c2_a_follow_up_sees_the_chat_and_edits_the_open_post(
    client: TestClient, db: Session
) -> None:
    chat = _start(client, "Draft a post on the next topic")
    post_id = chat["messages"][1]["refs"]["posts"][0]
    chat = _send(client, chat["id"], "Make this post shorter", post_id=post_id)
    assert len(chat["messages"]) == 4
    assert chat["messages"][3]["steps"][0]["tool"] == "rewrite_post"
    prompt = _agent_calls()[-1]["prompt"]
    assert "Draft a post on the next topic" in prompt  # the earlier turn is in the history
    assert f"Post #{post_id}:" in prompt  # and so is the open post
    post = db.get(models.ContentPost, post_id)
    assert post is not None
    db.refresh(post)
    assert post.body_markdown == "Fake revised body." and post.status == "draft"


def test_m44_c2_rewriting_an_approved_post_sends_it_back_for_review(
    client: TestClient, db: Session
) -> None:
    post = client.post("/content/draft", json={}).json()
    assert client.post(f"/content/{post['id']}/approve").status_code == 200
    chat = _start(client, "Rewrite this post with a punchier intro", post_id=post["id"])
    observation = chat["messages"][1]["steps"][0]["observation"]
    assert "needs another review" in observation
    assert client.get("/content/").json()["posts"][0]["status"] == "draft"


def test_m44_c3_the_agent_has_no_tool_that_approves_publishes_or_posts() -> None:
    assert set(content_agent.TOOLS) == {
        "list_posts",
        "read_post",
        "draft_post",
        "rewrite_post",
        "research_topics",
        "plan_calendar",
        "draft_social",
        "draft_script",
    }


def test_m44_c3_an_unknown_tool_is_refused_and_nothing_is_published(
    client: TestClient, db: Session
) -> None:
    post = client.post("/content/draft", json={}).json()
    fake_llm.scripts["content_agent"] = [
        json.dumps({"thought": "x", "tool": "publish_post", "args": {"post_id": post["id"]}}),
        json.dumps({"thought": "y", "reply": "I can't publish; you do that."}),
    ]
    chat = _start(client, "Publish it now", post_id=post["id"])
    assert "no tool called 'publish_post'" in chat["messages"][1]["steps"][0]["observation"]
    assert (
        db.query(models.ContentPost).filter(models.ContentPost.status == "published").count() == 0
    )


def test_m44_c3_a_tool_error_becomes_an_observation_the_agent_explains(
    client: TestClient, db: Session
) -> None:
    post = client.post("/content/draft", json={}).json()  # a draft: social needs approval
    chat = _start(client, "Turn this into a LinkedIn post", post_id=post["id"])
    step = chat["messages"][1]["steps"][0]
    assert step["tool"] == "draft_social"
    assert step["observation"].startswith("Error: Approve the blog post")
    assert db.query(models.SocialPost).count() == 0


def test_m44_c4_the_agent_stops_after_the_step_limit(client: TestClient) -> None:
    looping = json.dumps({"thought": "again", "tool": "list_posts", "args": {}})
    fake_llm.scripts["content_agent"] = [looping] * content_agent.MAX_STEPS
    chat = _start(client, "Keep looking")
    assert len(_agent_calls()) == content_agent.MAX_STEPS
    reply = chat["messages"][1]
    assert len(reply["steps"]) == content_agent.MAX_STEPS - 1
    assert reply["text"].startswith("I ran out of steps")
    assert "the last step: give your final reply now" in _agent_calls()[-1]["prompt"]


def test_m44_c4_a_reply_that_isnt_json_is_used_as_the_answer(client: TestClient) -> None:
    fake_llm.scripts["content_agent"] = ["Short answer: lead with the problem."]
    chat = _start(client, "How should I open a post?")
    assert chat["messages"][1]["text"] == "Short answer: lead with the problem."


def test_m44_c4_a_budget_trip_stops_the_turn_and_saves_no_chat(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAX_COST_PER_RUN_USD", "0.000001")
    res = client.post("/content/chats/", json={"message": "Draft a post on the next topic"})
    assert res.status_code == 402
    assert db.query(models.ContentChat).count() == 0


def test_m44_c4_chat_text_reaches_the_model_as_data(client: TestClient) -> None:
    _start(client, "What about {{ 7*7 }} in a title?")
    prompt = _agent_calls()[0]["prompt"]
    assert "{{ 7*7 }}" in prompt and "<<<DATA" in prompt


def test_m44_c5_chats_are_listed_reopened_and_deleted(client: TestClient) -> None:
    first = _start(client, "How should I open a post?")
    second = _start(client, "Plan the calendar")
    assert [c["id"] for c in client.get("/content/chats/").json()] == [second["id"], first["id"]]
    again = client.get(f"/content/chats/{first['id']}").json()
    assert [m["role"] for m in again["messages"]] == ["user", "assistant"]
    assert client.delete(f"/content/chats/{first['id']}").status_code == 204
    assert client.get(f"/content/chats/{first['id']}").status_code == 404
    assert (
        client.post(f"/content/chats/{first['id']}/messages", json={"message": "hi"}).status_code
        == 404
    )


def test_m44_c5_chats_belong_to_their_workspace(client: TestClient, db: Session) -> None:
    other = models.Workspace(name="Other Co", created_at=datetime.now(timezone.utc))
    db.add(other)
    db.commit()
    mine = _start(client, "How should I open a post?")
    headers = {"x-workspace-id": str(other.id)}
    assert client.get("/content/chats/", headers=headers).json() == []
    assert client.get(f"/content/chats/{mine['id']}", headers=headers).status_code == 404


def test_m44_c5_an_empty_message_is_refused(client: TestClient) -> None:
    assert client.post("/content/chats/", json={"message": ""}).status_code == 422
