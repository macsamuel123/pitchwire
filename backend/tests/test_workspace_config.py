"""Each workspace has its own settings, brand and keys (M40)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from conftest import REPO_ROOT, TEST_API_TOKEN
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
import tenancy
from consultancy import loader
from services import credentials, workspace


def _new_workspace(db: Session) -> int:
    row = models.Workspace(name="Second Co", created_at=datetime.now(timezone.utc))
    db.add(row)
    db.commit()
    return row.id


def _as(workspace_id: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {TEST_API_TOKEN}", tenancy.HEADER: str(workspace_id)}


@pytest.fixture
def provider() -> None:
    """What startup registers: each workspace's saved settings load on first use."""
    loader.set_provider(workspace.overrides_for)


def test_m40_c1_settings_and_brand_are_per_workspace(
    client: TestClient, db: Session, provider: None
) -> None:
    second = _new_workspace(db)
    theirs = client.get("/settings/", headers=_as(second)).json()
    saved = client.put(
        "/settings/company",
        headers=_as(second),
        json={**theirs["company"], "name": "Northwind Advisory"},
    )
    assert saved.status_code == 200, saved.text
    client.put(
        "/settings/brand",
        headers=_as(second),
        json={"app_name": "Northwind Growth", "logo_url": "", "accent": "teal"},
    )
    assert (
        client.get("/config/public", headers=_as(second)).json()["company"]["name"]
        == "Northwind Advisory"
    )
    assert (
        client.get("/config/public", headers=_as(second)).json()["brand"]["app_name"]
        == "Northwind Growth"
    )
    mine = client.get("/config/public").json()
    assert (
        mine["company"]["name"] == "Harborline Analytics"
        and mine["brand"]["app_name"] == "Pitchwire"
    )

    # Setup is finished per workspace.
    client.post("/settings/setup-complete", headers=_as(second))
    assert client.get("/settings/", headers=_as(second)).json()["setup_complete"] is True
    assert client.get("/settings/").json()["setup_complete"] is False

    # A fresh process reads each workspace's saved settings back from the database.
    loader.forget_overrides()
    with tenancy.use(second):
        assert loader.get_config().company.name == "Northwind Advisory"
    assert loader.get_config().company.name == "Harborline Analytics"


def test_m40_c2_keys_are_per_workspace_and_only_workspace_1_uses_env_vars(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    second = _new_workspace(db)
    monkeypatch.setenv("SERPAPI_KEY", "deployment-key-0000")
    # Workspace 1 (self-hosting) falls back to the server's env vars; others never do.
    assert credentials.get("SERPAPI_KEY") == "deployment-key-0000"
    with tenancy.use(second):
        assert credentials.get("SERPAPI_KEY") == ""
    view = {c["key"]: c for c in client.get("/connections/", headers=_as(second)).json()}
    assert view["serpapi"]["fields"][0]["source"] == "none"
    assert "0000" not in client.get("/connections/", headers=_as(second)).text

    client.put(
        "/connections/hunter", headers=_as(second), json={"HUNTER_API_KEY": "second-co-key-1111"}
    )
    with tenancy.use(second):
        assert credentials.get("HUNTER_API_KEY") == "second-co-key-1111"
    monkeypatch.delenv("HUNTER_API_KEY", raising=False)
    assert credentials.get("HUNTER_API_KEY") == ""
    credentials.reset_memory()
    with tenancy.use(second):
        assert credentials.get("HUNTER_API_KEY") == "second-co-key-1111"


def test_m40_c3_the_starter_config_is_valid_and_neutral() -> None:
    config = loader.load_config(REPO_ROOT / "config.starter")
    assert config.company.name == "Your company"
    assert config.case_studies == []
    assert config.company.content.enabled is False
    text = " ".join(p.read_text(encoding="utf-8") for p in (REPO_ROOT / "config.starter").iterdir())
    assert "Harborline" not in text and "harborline" not in text


def test_m40_c3_a_new_workspace_starts_from_the_starter_config_and_needs_setup(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch, provider: None
) -> None:
    monkeypatch.setenv("CONSULTANCY_CONFIG", str(REPO_ROOT / "config.starter"))
    loader.reset_cache()
    second = _new_workspace(db)
    data = client.get("/settings/", headers=_as(second)).json()
    assert data["setup_complete"] is False
    assert data["company"]["name"] == "Your company"
    loader.reset_cache()
