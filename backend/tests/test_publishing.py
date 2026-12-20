"""Publishing approved posts to the site's own Postgres table (M25)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from services import publisher


@pytest.fixture
def site_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[sa.Engine]:
    """A stand-in for the site's database, with the table from docs/publish_table.sql."""
    url = f"sqlite:///{tmp_path / 'site.db'}"
    monkeypatch.setenv("PUBLISH_DATABASE_URL", url)
    publisher.reset()
    engine = sa.create_engine(url)
    publisher.table("blog_posts").metadata.create_all(engine)
    yield engine
    publisher.reset()
    engine.dispose()


def _rows(engine: sa.Engine) -> list[dict]:  # type: ignore[type-arg]
    with engine.connect() as conn:
        result = conn.execute(sa.text("select * from blog_posts order by slug"))
        return [dict(r._mapping) for r in result]


def _approved(client: TestClient) -> dict:  # type: ignore[type-arg]
    post = client.post("/content/draft", json={}).json()
    return client.post(f"/content/{post['id']}/approve").json()  # type: ignore[no-any-return]


def test_m25_c1_publishing_writes_the_post_and_twice_changes_nothing(
    client: TestClient, site_db: sa.Engine
) -> None:
    post = _approved(client)
    published = client.post(f"/content/{post['id']}/publish").json()
    assert published["status"] == "published"
    assert published["live"] is True
    assert published["published_url"] == f"https://harborline.example/blog/{post['slug']}"
    rows = _rows(site_db)
    assert [r["slug"] for r in rows] == [post["slug"]]
    assert rows[0]["title"] == post["title"]
    assert rows[0]["body_markdown"] == post["body_markdown"]
    # A second publish is refused (the post is no longer approved) and the site is unchanged.
    assert client.post(f"/content/{post['id']}/publish").status_code == 409
    assert len(_rows(site_db)) == 1


def test_m25_c2_only_approved_posts_publish(client: TestClient, site_db: sa.Engine) -> None:
    post = client.post("/content/draft", json={}).json()
    assert client.post(f"/content/{post['id']}/publish").status_code == 409
    assert _rows(site_db) == []


def test_m25_c3_an_edit_keeps_the_live_version_until_republished(
    client: TestClient, site_db: sa.Engine
) -> None:
    post = _approved(client)
    client.post(f"/content/{post['id']}/publish")
    edit = {"title": "A renamed post", "summary": "New.", "body_markdown": "New body."}
    edited = client.put(f"/content/{post['id']}", json=edit).json()
    assert edited["status"] == "draft" and edited["live"] is True
    assert [r["title"] for r in _rows(site_db)] == [post["title"]]  # old version still live
    client.post(f"/content/{post['id']}/approve")
    again = client.post(f"/content/{post['id']}/publish").json()
    rows = _rows(site_db)
    assert [r["slug"] for r in rows] == ["a-renamed-post"]  # old slug's row removed
    assert rows[0]["body_markdown"] == "New body."
    assert again["published_url"].endswith("/a-renamed-post")


def test_m25_c4_unpublish_deletes_the_row_and_returns_to_approved(
    client: TestClient, site_db: sa.Engine
) -> None:
    post = _approved(client)
    client.post(f"/content/{post['id']}/publish")
    back = client.post(f"/content/{post['id']}/unpublish").json()
    assert back["status"] == "approved" and back["live"] is False
    assert back["published_url"] is None
    assert _rows(site_db) == []
    assert client.post(f"/content/{post['id']}/unpublish").status_code == 409


def test_m25_c5_no_database_url_is_a_409_and_nothing_changes(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PUBLISH_DATABASE_URL", raising=False)
    post = _approved(client)
    response = client.post(f"/content/{post['id']}/publish")
    assert response.status_code == 409
    assert "PUBLISH_DATABASE_URL" in response.json()["detail"]
    assert client.get("/content/").json()["posts"][0]["status"] == "approved"


def test_m25_c5_publishing_off_in_config_is_a_409(
    client: TestClient, site_db: sa.Engine, config_override
) -> None:  # type: ignore[no-untyped-def]
    post = _approved(client)
    acme = config_override("acme_legal_ops")
    assert acme.company.content.publish.enabled is False
    assert client.get("/content/").json()["publish_enabled"] is False
    response = client.post(f"/content/{post['id']}/publish")
    assert response.status_code == 409
    assert _rows(site_db) == []


def test_m25_c6_postgres_must_be_on_the_publishing_allow_list(
    client: TestClient, site_db: sa.Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services import providers

    post = _approved(client)
    real = providers.allowed
    monkeypatch.setattr(
        providers, "allowed", lambda kind: [] if kind == "publishing" else real(kind)
    )
    response = client.post(f"/content/{post['id']}/publish")
    assert response.status_code == 403
    assert _rows(site_db) == []
    assert client.get("/content/").json()["posts"][0]["status"] == "approved"


def test_m25_c7_a_database_error_is_a_502_and_the_post_stays_approved(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PUBLISH_DATABASE_URL", f"sqlite:///{tmp_path / 'empty.db'}")  # no table
    publisher.reset()
    post = _approved(client)
    response = client.post(f"/content/{post['id']}/publish")
    assert response.status_code == 502
    assert client.get("/content/").json()["posts"][0]["status"] == "approved"
    publisher.reset()


@pytest.mark.postgres
def test_m25_c1_upsert_on_real_postgres(postgres: sa.Engine) -> None:
    """The ON CONFLICT path, against the docs/publish_table.sql table."""
    from datetime import datetime, timezone
    from pathlib import Path as P

    sql = (P(__file__).resolve().parents[2] / "docs" / "publish_table.sql").read_text()
    statements = [s for s in sql.split(";") if s.strip() and "create table" in s.lower()]
    with postgres.begin() as conn:
        conn.execute(sa.text("drop table if exists blog_posts"))
        conn.execute(sa.text(statements[0]))
    url = postgres.url.render_as_string(hide_password=False)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PUBLISH_DATABASE_URL", url)
        publisher.reset()
        now = datetime.now(timezone.utc)
        for body in ("one", "two"):
            publisher.upsert(
                "blog_posts",
                slug="s",
                title="t",
                summary="s",
                body_markdown=body,
                published_at=now,
                updated_at=now,
            )
        with postgres.connect() as conn:
            rows = conn.execute(sa.text("select body_markdown from blog_posts")).all()
        assert [r[0] for r in rows] == ["two"]
        publisher.remove("blog_posts", "s")
        with postgres.begin() as conn:
            assert conn.execute(sa.text("select count(*) from blog_posts")).scalar() == 0
            conn.execute(sa.text("drop table blog_posts"))
    publisher.reset()
