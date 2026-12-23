"""The one-command local demo (M31): the seed fills an empty database through the real app."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
from cli import demo


@pytest.fixture
def seeded(client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("FAKE_PROVIDERS", "true")
    monkeypatch.setenv("HUNTER_API_KEY", "fake")
    demo.seed()
    db.expire_all()
    return client


def test_m31_c1_the_seed_fills_every_page(seeded: TestClient, db: Session) -> None:
    data = demo.load()
    overview = seeded.get("/overview/").json()
    assert overview["stats"] == {
        "total": len(data["leads"]), "draft": 7, "approved": 2, "rejected": 1, "sent": 4,
        "filtered": len(data["filtered"]),
    }  # fmt: skip
    assert overview["actions"]["followups_due"] == 2, "two follow-up drafts wait for approval"
    assert overview["actions"]["unread_replies"] == 1, "one interested reply"
    assert sum(s["count"] for s in overview["signals"]) == len(data["leads"])
    calendar = seeded.get("/content/").json()
    assert [p["status"] for p in calendar["posts"]] == ["approved"]
    assert calendar["posts"][0]["social"] and calendar["posts"][0]["media"]
    assert len(calendar["plan"]) == 4 and len(calendar["proposals"]) == 2
    assert len(seeded.get("/blacklist/").json()) == 4
    assert seeded.get("/settings/").json()["setup_complete"] is True


def test_m31_c2_seeded_copy_is_fictional_and_free_of_placeholders(
    seeded: TestClient, db: Session
) -> None:
    for lead in db.query(models.Lead):
        assert lead.contact_email and lead.contact_email.endswith(".example")
        assert "Fake" not in (lead.draft_pitch_text or "")
    post = seeded.get("/content/").json()["posts"][0]
    assert "fake" not in post["body_markdown"].lower()
    assert "fake" not in post["social"][0]["text"].lower()


def test_m31_c3_the_seed_refuses_a_database_with_leads(seeded: TestClient) -> None:
    with pytest.raises(SystemExit, match="already has leads"):
        demo.seed()


def test_m31_c3_the_seed_refuses_without_fake_providers(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    with pytest.raises(SystemExit, match="FAKE_PROVIDERS"):
        demo.seed()


def test_m31_c4_the_seed_needs_a_demo_file_in_the_config(
    client: TestClient, config_override: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A config without demo_seed.json (here the second fixture config) is refused."""
    monkeypatch.setenv("FAKE_PROVIDERS", "true")
    config_override("acme_legal_ops")  # type: ignore[operator]
    with pytest.raises(SystemExit, match="demo_seed.json"):
        demo.seed()
