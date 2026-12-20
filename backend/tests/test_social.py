"""Social posts from approved blog posts, posted through one service (M28)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from consultancy.loader import get_config
from fakes import http as fake_http
from fakes.llm import fake_llm
from services import publisher

PLATFORMS = list(get_config().company.content.social.platforms)


def _ayrshare_calls() -> list[dict]:  # type: ignore[type-arg]
    return [c for c in fake_http.fake_calls if c["provider"] == "ayrshare"]


def _approved_post(client: TestClient) -> dict:  # type: ignore[type-arg]
    post = client.post("/content/draft", json={}).json()
    return client.post(f"/content/{post['id']}/approve").json()  # type: ignore[no-any-return]


def _approved_social(client: TestClient) -> dict:  # type: ignore[type-arg]
    post = _approved_post(client)
    row = client.post(f"/content/{post['id']}/social").json()
    return client.post(f"/content/social/{row['id']}/approve").json()  # type: ignore[no-any-return]


@pytest.fixture(autouse=True)
def _clear_calls() -> Iterator[None]:
    fake_http.fake_calls.clear()
    yield
    fake_http.fake_calls.clear()


def test_m28_c1_a_social_post_is_drafted_only_from_an_approved_blog(client: TestClient) -> None:
    post = client.post("/content/draft", json={}).json()
    assert client.post(f"/content/{post['id']}/social").status_code == 409
    client.post(f"/content/{post['id']}/approve")
    row = client.post(f"/content/{post['id']}/social").json()
    assert row["status"] == "draft"
    assert row["platforms"] == PLATFORMS
    assert row["text"].startswith("A fake social post")
    listed = client.get("/content/").json()["posts"][0]["social"]
    assert [s["id"] for s in listed] == [row["id"]]
    prompt = str([c for c in fake_llm.calls if c["feature"] == "content_social"][-1]["prompt"])
    assert post["title"] in prompt


def test_m28_c2_a_published_blog_link_is_added_exactly(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"sqlite:///{tmp_path / 'site.db'}"
    monkeypatch.setenv("PUBLISH_DATABASE_URL", url)
    publisher.reset()
    engine = sa.create_engine(url)
    publisher.table("blog_posts").metadata.create_all(engine)
    post = _approved_post(client)
    live = client.post(f"/content/{post['id']}/publish").json()
    row = client.post(f"/content/{post['id']}/social").json()
    assert row["text"].endswith(f"\n\n{live['published_url']}")
    prompt = str([c for c in fake_llm.calls if c["feature"] == "content_social"][-1]["prompt"])
    assert live["published_url"] not in prompt
    publisher.reset()
    engine.dispose()


def test_m28_c3_posting_needs_approval_and_goes_out_once(client: TestClient) -> None:
    post = _approved_post(client)
    row = client.post(f"/content/{post['id']}/social").json()
    assert client.post(f"/content/social/{row['id']}/post").status_code == 409
    assert _ayrshare_calls() == []
    client.post(f"/content/social/{row['id']}/approve")
    posted = client.post(f"/content/social/{row['id']}/post").json()
    assert posted["status"] == "posted"
    assert [r["platform"] for r in posted["results"]] == PLATFORMS
    assert posted["results"][0]["url"].startswith("https://social.example/")
    (call,) = _ayrshare_calls()
    assert call["method"] == "POST"
    assert client.post(f"/content/social/{row['id']}/post").status_code == 409
    assert len(_ayrshare_calls()) == 1, "never posted twice"


def test_m28_c4_banned_strings_and_length_block_approval(client: TestClient) -> None:
    banned = get_config().company.banned_strings[0]
    post = _approved_post(client)
    row = client.post(f"/content/{post['id']}/social").json()
    bad = client.put(f"/content/social/{row['id']}", json={"text": f"Thanks {banned}"}).json()
    assert bad["warnings"] == [banned]
    assert client.post(f"/content/social/{row['id']}/approve").status_code == 409
    long = client.put(f"/content/social/{row['id']}", json={"text": "x" * 2001}).json()
    assert long["warnings"] == ["longer than 2000 characters"]
    assert client.post(f"/content/social/{row['id']}/approve").status_code == 409
    client.put(f"/content/social/{row['id']}", json={"text": "Fine now."})
    assert client.post(f"/content/social/{row['id']}/approve").json()["status"] == "approved"
    assert client.put(f"/content/social/{row['id']}", json={"text": " "}).status_code == 422


def test_m28_c5_a_refusal_is_recorded_as_failed_and_can_be_retried(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = _approved_social(client)
    original = fake_http.FakeHttpClient.request
    answers = [
        httpx.Response(400, json={"status": "error", "errors": [{"message": "Not linked"}]}),
    ]

    async def refusing(self, method, url, **kwargs):  # type: ignore[no-untyped-def]
        if self.provider == "ayrshare" and answers:
            fake_http.fake_calls.append({"provider": "ayrshare", "method": method, "url": url})
            response = answers.pop(0)
            response.request = httpx.Request(method, url)
            return response
        return await original(self, method, url, **kwargs)

    monkeypatch.setattr(fake_http.FakeHttpClient, "request", refusing)
    response = client.post(f"/content/social/{row['id']}/post")
    assert response.status_code == 502
    failed = client.get("/content/").json()["posts"][0]["social"][0]
    assert failed["status"] == "failed" and "Not linked" in failed["error"]
    retried = client.post(f"/content/social/{row['id']}/post").json()
    assert retried["status"] == "posted" and retried["error"] is None
    assert len(_ayrshare_calls()) == 2


def test_m28_c5_a_timeout_says_to_check_before_retrying(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = _approved_social(client)

    async def slow(self, method, url, **kwargs):  # type: ignore[no-untyped-def]
        raise httpx.ReadTimeout("slow", request=httpx.Request(method, url))

    monkeypatch.setattr(fake_http.FakeHttpClient, "request", slow)
    assert client.post(f"/content/social/{row['id']}/post").status_code == 502
    failed = client.get("/content/").json()["posts"][0]["social"][0]
    assert failed["status"] == "failed"
    assert "Check the networks before retrying" in failed["error"]


def test_m28_c6_ayrshare_must_be_on_the_publishing_allow_list(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services import providers

    row = _approved_social(client)
    real = providers.allowed
    monkeypatch.setattr(
        providers, "allowed", lambda kind: [] if kind == "publishing" else real(kind)
    )
    assert client.post(f"/content/social/{row['id']}/post").status_code == 403
    assert _ayrshare_calls() == []


def test_m28_c7_social_off_is_a_409_with_no_calls(client: TestClient, config_override) -> None:  # type: ignore[no-untyped-def]
    post = _approved_post(client)
    config_override("acme_legal_ops")
    assert client.post(f"/content/{post['id']}/social").status_code == 409
    assert client.get("/content/").json()["social_enabled"] is False
    assert [c for c in fake_llm.calls if c["feature"] == "content_social"] == []


def test_m28_c8_posting_counts_toward_the_daily_paid_api_cap(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, db
) -> None:  # type: ignore[no-untyped-def]
    import models

    row = _approved_social(client)
    client.post(f"/content/social/{row['id']}/post")
    usage = db.query(models.ApiUsage).filter(models.ApiUsage.provider == "ayrshare").all()
    assert [u.feature for u in usage] == ["publish"]
