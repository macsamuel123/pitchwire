"""Workspaces: every row belongs to one, and a workspace sees only its own (M39)."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

import pytest
import sqlalchemy as sa
from conftest import TEST_API_TOKEN, downgrade, migrate
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
import tenancy

CSV = (
    "company_name,company_domain,contact_name,contact_email,contact_title,country,notes\n"
    "Zephyrline Freight Example,zephyrline.example,Ada Quill,ada@zephyrline.example,COO,CA,"
    "Rebuilding warehouse reporting\n"
)


def _new_workspace(db: Session, name: str = "Second Co") -> int:
    workspace = models.Workspace(name=name, created_at=datetime.now(timezone.utc))
    db.add(workspace)
    db.commit()
    return workspace.id


def _as(workspace_id: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {TEST_API_TOKEN}", tenancy.HEADER: str(workspace_id)}


def test_m39_c2_a_workspace_sees_only_its_own_leads(client: TestClient, db: Session) -> None:
    second = _new_workspace(db)
    imported = client.post("/leads/import", files={"file": ("a.csv", CSV.encode())})
    assert imported.status_code == 200, imported.text
    mine = client.get("/leads/").json()
    lead_id = mine["items"][0]["id"] if isinstance(mine, dict) else mine[0]["id"]

    theirs = client.get("/leads/", headers=_as(second))
    assert "Zephyrline" not in theirs.text
    assert client.get(f"/leads/{lead_id}", headers=_as(second)).status_code == 404
    assert client.post(f"/leads/{lead_id}/approve", headers=_as(second)).status_code == 404
    assert client.get("/leads/stats", headers=_as(second)).json()["total"] == 0
    # The first workspace still has it, untouched.
    assert client.get(f"/leads/{lead_id}").json()["status"] == "DRAFT"


def test_m39_c2_the_same_company_can_be_a_lead_in_two_workspaces(
    client: TestClient, db: Session
) -> None:
    second = _new_workspace(db)
    assert client.post("/leads/import", files={"file": ("a.csv", CSV.encode())}).status_code == 200
    again = client.post(
        "/leads/import", headers=_as(second), files={"file": ("a.csv", CSV.encode())}
    )
    assert again.status_code == 200
    assert again.json()["created"] == 1
    counts = db.execute(
        sa.select(models.Lead.workspace_id, sa.func.count())
        .group_by(models.Lead.workspace_id)
        .execution_options(all_workspaces=True)
    ).all()
    assert sorted(counts) == [(1, 1), (second, 1)]


def test_m39_c2_blacklists_suppressions_and_usage_are_per_workspace(
    client: TestClient, db: Session
) -> None:
    second = _new_workspace(db)
    client.post("/blacklist/", json={"name": "Quickhire Agency", "type": "company"})
    assert client.get("/blacklist/", headers=_as(second)).json() == []
    # Rows written from a request land in that request's workspace.
    client.post("/leads/import", headers=_as(second), files={"file": ("a.csv", CSV.encode())})
    rows = db.execute(
        sa.select(models.Lead.workspace_id).execution_options(all_workspaces=True)
    ).scalars()
    assert set(rows) == {second}


def test_m39_c3_an_unknown_or_malformed_workspace_is_refused(client: TestClient) -> None:
    assert client.get("/leads/", headers=_as(999)).status_code == 404
    bad = {"Authorization": f"Bearer {TEST_API_TOKEN}", tenancy.HEADER: "1 OR 1=1"}
    assert client.get("/leads/", headers=bad).status_code == 404
    # Without the token, the workspace isn't even looked up.
    no_token = {"Authorization": "", tenancy.HEADER: "999"}
    assert client.get("/leads/", headers=no_token).status_code == 401


def test_m39_c3_every_read_route_hides_another_workspace(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fill workspace 1 with the whole demo, then read every GET route as an empty workspace
    and check none of workspace 1's names or ids show up."""
    from cli import demo

    monkeypatch.setenv("HUNTER_API_KEY", "fake")
    demo.seed()
    second = _new_workspace(db, "Empty Co")
    names = [row["company"] for row in demo.load()["leads"]]
    lead_ids = db.execute(sa.select(models.Lead.id)).scalars().all()
    post_ids = db.execute(sa.select(models.ContentPost.id)).scalars().all()
    assert names and lead_ids and post_ids

    checked = 0
    for route in client.app.routes:  # type: ignore[attr-defined]
        if not isinstance(route, APIRoute) or "GET" not in route.methods:
            continue
        path = route.path
        if path in ("/health", "/unsubscribe"):
            continue
        params = re.findall(r"{(\w+)}", path)
        if params:
            ids = post_ids if "content" in path else lead_ids
            path = re.sub(r"{\w+}", str(ids[0]), path)
        response = client.get(path, headers=_as(second))
        assert response.status_code in (200, 404, 422), (path, response.status_code)
        for name in names:
            assert name not in response.text, (route.path, name)
        checked += 1
    assert checked > 20


def _seed_022(url: str) -> None:
    engine = sa.create_engine(url)
    with engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO leads (company_name, job_title, status, created_at, dedupe_key) "
                "VALUES ('Old Co', 'Analyst', 'DRAFT', CURRENT_TIMESTAMP, 'old-co')"
            )
        )
    engine.dispose()


def _roundtrip(url: str) -> None:
    migrate(url, "head")
    downgrade(url, "022")  # the postgres fixture starts at head; a fresh file goes there first
    _seed_022(url)
    migrate(url, "023")
    engine = sa.create_engine(url)
    with engine.begin() as conn:
        assert conn.execute(sa.text("SELECT workspace_id FROM leads")).scalar_one() == 1
        conn.execute(
            sa.text(
                "INSERT INTO workspaces (id, name, created_at) VALUES (2, 'B', CURRENT_TIMESTAMP)"
            )
        )
        # The same dedupe key is allowed in another workspace.
        conn.execute(
            sa.text(
                "INSERT INTO leads (company_name, job_title, status, created_at, dedupe_key, "
                "workspace_id) VALUES ('Old Co', 'Analyst', 'DRAFT', CURRENT_TIMESTAMP, "
                "'old-co', 2)"
            )
        )
    engine.dispose()
    downgrade(url, "022")
    engine = sa.create_engine(url)
    with engine.begin() as conn:
        assert conn.execute(sa.text("SELECT company_name FROM leads")).scalars().all() == ["Old Co"]
    engine.dispose()


def test_m39_c1_migration_keeps_rows_in_workspace_1_and_downgrade_keeps_only_it_sqlite(
    tmp_path: Path,
) -> None:
    _roundtrip(f"sqlite:///{tmp_path / 'm.db'}")


@pytest.mark.postgres
def test_m39_c1_migration_keeps_rows_in_workspace_1_and_downgrade_keeps_only_it_postgres(
    postgres: sa.Engine,
) -> None:
    _roundtrip(str(postgres.url.render_as_string(hide_password=False)))


def test_m42_c1_the_dashboard_server_creates_a_workspace_for_a_new_sign_up(
    client: TestClient, db: Session
) -> None:
    res = client.post("/admin/workspaces", json={"name": "  Ready   Co  "})
    assert res.status_code == 201
    body = res.json()
    assert body["name"] == "Ready Co" and body["id"] > 1
    assert db.get(models.Workspace, body["id"]) is not None


def test_m42_c1_workspace_creation_refuses_requests_through_the_proxy(
    client: TestClient,
) -> None:
    # The proxy always names a workspace; a request that does is never served here.
    res = client.post("/admin/workspaces", json={"name": "x"}, headers={"x-workspace-id": "1"})
    assert res.status_code == 404


def test_m42_c1_workspace_creation_needs_the_api_token(client: TestClient) -> None:
    res = client.post("/admin/workspaces", json={"name": "x"}, headers={"Authorization": ""})
    assert res.status_code == 401
