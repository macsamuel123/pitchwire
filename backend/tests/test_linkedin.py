"""LinkedIn: posting through Upload-Post, post engagers as signals, and messages sent by hand
(M51)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
from fakes import http as fake_http
from fakes.llm import fake_llm

ENGAGERS = "\n".join(
    [
        "Full Name,Headline,Company Name,LinkedIn URL,Reaction",
        "Alex Rivera,Head of Operations,Harbourline Freight Example,"
        "https://social.example/in/alex-rivera,COMMENT",
        "Sam Lee,Founder,,https://social.example/in/sam-lee,LIKE",
        ",Analyst,Nameless Example,,LIKE",
        "Jo Park,Data Lead,Harbourline Freight Example,not-a-url,REPOST",
    ]
)


@pytest.fixture(autouse=True)
def _clear_calls() -> Iterator[None]:
    fake_http.fake_calls.clear()
    yield
    fake_http.fake_calls.clear()


@pytest.fixture
def upload_post(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Upload-Post saved for workspace 1 (env fallback); returns the bodies it was sent."""
    monkeypatch.setenv("UPLOAD_POST_API_KEY", "test-upload-post")
    monkeypatch.setenv("UPLOAD_POST_USER", "fortune")
    sent: list[dict[str, Any]] = []
    original = fake_http.FakeHttpClient.request

    async def spy(self, method, url, **kwargs):  # type: ignore[no-untyped-def]
        if self.provider == "upload_post":
            sent.append({"json": kwargs.get("json"), "headers": kwargs.get("headers")})
        return await original(self, method, url, **kwargs)

    monkeypatch.setattr(fake_http.FakeHttpClient, "request", spy)
    return sent


def _approved_social(client: TestClient) -> dict[str, Any]:
    post = client.post("/content/draft", json={}).json()
    client.post(f"/content/{post['id']}/approve")
    row = client.post(f"/content/{post['id']}/social").json()
    return client.post(f"/content/social/{row['id']}/approve").json()  # type: ignore[no-any-return]


# ── M51-C1: Upload-Post ──────────────────────────────────────────────────────


def test_m51_c1_with_its_key_posts_go_through_upload_post_to_the_personal_profile(
    client: TestClient, upload_post: list[dict[str, Any]]
) -> None:
    row = _approved_social(client)
    posted = client.post(f"/content/social/{row['id']}/post").json()
    assert posted["status"] == "posted"
    assert {c["provider"] for c in fake_http.fake_calls} == {"upload_post"}
    (call,) = upload_post
    body = call["json"]
    assert body["user"] == "fortune" and body["title"] == row["text"]
    assert body["target_linkedin_page_id"] == "personal"
    assert "twitter" not in body["platform"]  # our "twitter" is their "x"
    assert call["headers"]["Authorization"] == "Apikey test-upload-post"
    assert call["headers"]["Idempotency-Key"].startswith(f"pitchwire-social-1-{row['id']}-")
    linkedin = next(r for r in posted["results"] if r["platform"] == "linkedin")
    assert linkedin["url"] == "https://social.example/linkedin/fortune/fake-1"
    assert client.post(f"/content/social/{row['id']}/post").status_code == 409  # once only


def test_m51_c1_a_page_id_posts_to_that_company_page(
    client: TestClient, upload_post: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("UPLOAD_POST_LINKEDIN_PAGE_ID", "12345")
    row = _approved_social(client)
    client.post(f"/content/social/{row['id']}/post")
    assert upload_post[0]["json"]["target_linkedin_page_id"] == "12345"


def test_m51_c1_without_its_key_ayrshare_is_still_used(client: TestClient) -> None:
    row = _approved_social(client)
    assert client.post(f"/content/social/{row['id']}/post").json()["status"] == "posted"
    assert {c["provider"] for c in fake_http.fake_calls} == {"ayrshare"}


def test_m51_c1_a_platform_failure_is_recorded_and_can_be_retried(
    client: TestClient, upload_post: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    row = _approved_social(client)
    original = fake_http.FakeHttpClient.request
    answers = [
        httpx.Response(
            200,
            json={"success": True, "results": {"linkedin": {"success": False, "error": "Expired"}}},
        )
    ]

    async def refusing(self, method, url, **kwargs):  # type: ignore[no-untyped-def]
        if self.provider == "upload_post" and answers:
            response = answers.pop(0)
            response.request = httpx.Request(method, url)
            return response
        return await original(self, method, url, **kwargs)

    monkeypatch.setattr(fake_http.FakeHttpClient, "request", refusing)
    assert client.post(f"/content/social/{row['id']}/post").status_code == 502
    failed = client.get("/content/").json()["posts"][0]["social"][0]
    assert failed["status"] == "failed" and "Expired" in failed["error"]
    assert client.post(f"/content/social/{row['id']}/post").json()["status"] == "posted"


def test_m51_c1_upload_post_must_be_on_the_publishing_allow_list(
    client: TestClient, upload_post: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    from services import providers

    row = _approved_social(client)
    real = providers.allowed
    monkeypatch.setattr(
        providers,
        "allowed",
        lambda kind: (
            [p for p in real(kind) if p != "upload_post"] if kind == "publishing" else real(kind)
        ),
    )
    assert client.post(f"/content/social/{row['id']}/post").status_code == 403
    assert upload_post == []


def test_m51_c1_upload_post_is_listed_in_connections(client: TestClient) -> None:
    connections = {c["key"]: c for c in client.get("/connections/").json()}
    fields = {f["name"]: f for f in connections["upload_post"]["fields"]}
    assert fields["UPLOAD_POST_API_KEY"]["secret"] is True
    assert fields["UPLOAD_POST_LINKEDIN_PAGE_ID"]["optional"] is True


# ── M51-C2: post engagers ────────────────────────────────────────────────────


def test_m51_c2_a_pasted_list_becomes_engagement_signals(client: TestClient, db: Session) -> None:
    result = client.post(
        "/signals/engagers",
        json={"text": ENGAGERS, "post_url": "https://social.example/posts/1"},
    ).json()
    assert result == {
        "rows": 4,
        "added": 2,
        "duplicates": 0,
        "skipped": 2,
        "skipped_reasons": ["row 3: no company", "row 4: no name"],
    }
    rows = {s.person_name: s for s in db.query(models.CompanySignal).all()}
    alex = rows["Alex Rivera"]
    assert alex.kind == "post_engagement" and alex.source == "engagers"
    assert alex.headline == "Alex Rivera commented on your post"
    assert alex.person_title == "Head of Operations"
    assert alex.person_url == "https://social.example/in/alex-rivera"
    assert alex.url == "https://social.example/posts/1" and alex.strength == 55
    assert rows["Jo Park"].headline == "Jo Park reposted your post"
    assert rows["Jo Park"].person_url is None  # not a link
    feed = client.get("/signals/", params={"kind": "post_engagement"}).json()
    assert {s["person_name"] for s in feed} == {"Alex Rivera", "Jo Park"}
    assert fake_http.fake_calls == [] and fake_llm.calls == []  # nothing paid


def test_m51_c2_importing_twice_adds_nobody_new(client: TestClient) -> None:
    client.post("/signals/engagers", json={"text": ENGAGERS})
    again = client.post("/signals/engagers", json={"text": ENGAGERS}).json()
    assert again["added"] == 0 and again["duplicates"] == 2


def test_m51_c2_a_list_without_name_or_company_columns_is_refused(client: TestClient) -> None:
    response = client.post("/signals/engagers", json={"text": "email,phone\na@b.example,1"})
    assert response.status_code == 422
    assert "name column" in response.json()["detail"]


def test_m51_c2_first_and_last_name_columns_and_semicolons_work(
    client: TestClient, db: Session
) -> None:
    text = "First Name;Last Name;Company\nMara;Quinn;Example Docks\n"
    assert client.post("/signals/engagers", json={"text": text}).json()["added"] == 1
    (row,) = db.query(models.CompanySignal).all()
    assert row.person_name == "Mara Quinn" and row.company_name == "Example Docks"


def test_m51_c2_an_engager_added_to_the_pipeline_becomes_the_contact(
    client: TestClient, db: Session
) -> None:
    client.post("/signals/engagers", json={"text": ENGAGERS})
    signal = db.query(models.CompanySignal).filter_by(person_name="Alex Rivera").one()
    added = client.post(f"/signals/{signal.id}/lead").json()
    lead = db.get(models.Lead, added["lead_id"])
    assert lead is not None and lead.source == "post_engagement"
    # Jo Park engaged later in the list but at the same time; the newest row wins.
    assert lead.contact_name in {"Alex Rivera", "Jo Park"}


# ── M51-C3: LinkedIn messages, sent by hand ──────────────────────────────────


def _engager_lead(client: TestClient, db: Session) -> models.Lead:
    client.post(
        "/signals/engagers",
        json={
            "text": "name,headline,company,profile url,engagement\n"
            "Alex Rivera,Head of Ops,Harbourline Freight Example,"
            "https://social.example/in/alex-rivera,comment"
        },
    )
    signal = db.query(models.CompanySignal).filter_by(person_name="Alex Rivera").one()
    lead_id = client.post(f"/signals/{signal.id}/lead").json()["lead_id"]
    lead = db.get(models.Lead, lead_id)
    assert lead is not None
    return lead


def test_m51_c3_a_message_is_drafted_for_the_engager(client: TestClient, db: Session) -> None:
    lead = _engager_lead(client, db)
    assert client.get(f"/dms/lead/{lead.id}").json() is None
    dm = client.post(f"/dms/lead/{lead.id}").json()
    assert dm["status"] == "draft" and dm["text"].startswith("Hi Alex, Thanks for engaging")
    assert dm["profile_url"] == "https://social.example/in/alex-rivera"
    assert dm["max_chars"] == 300 and dm["warnings"] == []
    call = next(c for c in fake_llm.calls if c["feature"] == "linkedin_dm")
    assert "<<<DATA" in call["prompt"] and "Alex Rivera commented on your post" in call["prompt"]
    # Redrafting keeps one message per lead.
    client.post(f"/dms/lead/{lead.id}")
    assert db.query(models.LinkedInDm).count() == 1


def test_m51_c3_marking_sent_is_recorded_once_and_never_touches_the_lead_status(
    client: TestClient, db: Session
) -> None:
    lead = _engager_lead(client, db)
    status_before = lead.status
    dm = client.post(f"/dms/lead/{lead.id}").json()
    edited = client.patch(f"/dms/{dm['id']}", json={"text": "x" * 301}).json()
    assert edited["warnings"] == ["301 characters; a connection note allows 300"]
    client.patch(f"/dms/{dm['id']}", json={"text": "Hi Alex, quick question?"})
    sent = client.post(f"/dms/{dm['id']}/sent").json()
    assert sent["status"] == "sent" and sent["sent_at"]
    assert client.post(f"/dms/{dm['id']}/sent").status_code == 409
    assert client.patch(f"/dms/{dm['id']}", json={"text": "again"}).status_code == 409
    assert client.post(f"/dms/lead/{lead.id}").status_code == 409
    db.refresh(lead)
    assert lead.status == status_before  # INV-9: only the email sender sets SENT
    events = db.query(models.LeadEvent).filter_by(lead_id=lead.id, type="dm_sent").all()
    assert len(events) == 1


def test_m51_c3_a_lead_without_an_engager_still_gets_a_message(
    client: TestClient, db: Session
) -> None:
    lead = models.Lead(
        company_name="Example Mills",
        job_title="Analyst",
        source="manual",
        status="DRAFT",
        contact_name="Robin Hale",
    )
    db.add(lead)
    db.commit()
    dm = client.post(f"/dms/lead/{lead.id}").json()
    assert dm["text"].startswith("Hi Robin, Saw your team") and dm["profile_url"] is None
    assert client.get("/dms/lead/999999").status_code == 404


# ── M51-C2: the engager webhook (Trigify or similar) ─────────────────────────


def _hook_path(url: str) -> str:
    return url.split("8000", 1)[1]


def test_m51_c2_a_webhook_link_is_shown_once_and_only_its_hash_is_stored(
    client: TestClient, db: Session
) -> None:
    assert client.get("/signals/engagers/webhook").json()["enabled"] is False
    made = client.post("/signals/engagers/webhook").json()
    assert made["url"].startswith("http://localhost:8000/hooks/engagers/")
    secret = made["url"].rsplit("/", 1)[1]
    status = client.get("/signals/engagers/webhook").json()
    assert status["enabled"] is True and status["url"] is None and status["hint"] == secret[-4:]
    (row,) = db.query(models.WebhookToken).all()
    assert secret not in row.token_hash and len(row.token_hash) == 64


def test_m51_c2_the_webhook_needs_no_api_token_and_adds_engagers(
    client: TestClient, db: Session
) -> None:
    path = _hook_path(client.post("/signals/engagers/webhook").json()["url"])
    anonymous = TestClient(client.app)
    body = {
        "data": [
            {
                "profile": {
                    "full_name": "Alex Rivera",
                    "headline": "Head of Operations",
                    "linkedin_url": "https://social.example/in/alex-rivera",
                },
                "company": {"name": "Harbourline Freight Example"},
                "reaction_type": "COMMENT",
                "post": {"url": "https://social.example/posts/9"},
            },
            {"profile": {"full_name": "No Company"}},
        ]
    }
    result = anonymous.post(path, json=body).json()
    assert result["added"] == 1 and result["skipped_reasons"] == ["row 2: no company"]
    row = db.query(models.CompanySignal).one()
    assert row.person_name == "Alex Rivera" and row.company_name == "Harbourline Freight Example"
    assert row.person_title == "Head of Operations"
    assert row.person_url == "https://social.example/in/alex-rivera"
    assert row.url == "https://social.example/posts/9"
    assert row.headline == "Alex Rivera commented on your post"
    assert row.workspace_id == 1
    # Sending the same engager again stores nothing new.
    assert anonymous.post(path, json=body["data"][0]).json()["duplicates"] == 1
    assert client.get("/signals/engagers/webhook").json()["last_used_at"] is not None


def test_m51_c2_a_wrong_or_replaced_secret_is_a_404(client: TestClient) -> None:
    anonymous = TestClient(client.app)
    assert anonymous.post("/hooks/engagers/not-a-secret", json={}).status_code == 404
    old = _hook_path(client.post("/signals/engagers/webhook").json()["url"])
    new = _hook_path(client.post("/signals/engagers/webhook").json()["url"])
    assert anonymous.post(old, json=[]).status_code == 404
    assert anonymous.post(new, json=[]).status_code == 200
    client.delete("/signals/engagers/webhook")
    assert anonymous.post(new, json=[]).status_code == 404


def test_m51_c2_a_secret_lands_in_its_own_workspace_and_ignores_a_workspace_header(
    client: TestClient, db: Session
) -> None:
    import tenancy

    second = models.Workspace(name="Second Co", created_at=datetime.now(timezone.utc))
    db.add(second)
    db.commit()
    headers = {tenancy.HEADER: str(second.id)}
    path = _hook_path(client.post("/signals/engagers/webhook", headers=headers).json()["url"])
    anonymous = TestClient(client.app)
    item = {"name": "Mara Quinn", "company": "Example Docks"}
    assert anonymous.post(path, json=item, headers={tenancy.HEADER: "1"}).status_code == 400
    assert anonymous.post(path, json=item).json()["added"] == 1
    assert client.get("/signals/").json() == []  # workspace 1 sees nothing
    theirs = client.get("/signals/", headers=headers).json()
    assert [s["person_name"] for s in theirs] == ["Mara Quinn"]


def test_m51_c2_the_webhook_is_rate_limited_and_size_capped(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services import webhooks

    monkeypatch.setattr(webhooks, "RATE_PER_MINUTE", 2)
    monkeypatch.setattr(
        webhooks, "_calls", __import__("collections").defaultdict(__import__("collections").deque)
    )
    path = _hook_path(client.post("/signals/engagers/webhook").json()["url"])
    anonymous = TestClient(client.app)
    assert anonymous.post(path, json=[]).status_code == 200
    assert anonymous.post(path, json=[]).status_code == 200
    assert anonymous.post(path, json=[]).status_code == 429
    monkeypatch.setattr(webhooks, "RATE_PER_MINUTE", 100)
    big = anonymous.post(path, content=b"[" + b" " * 1_000_001 + b"]")
    assert big.status_code == 413
    assert anonymous.post(path, content=b"not json").status_code == 422
