"""Workspace settings saved in the dashboard (M33)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
from consultancy import loader
from consultancy.loader import ConfigError
from services import workspace


def _settings(client: TestClient) -> dict:  # type: ignore[type-arg]
    response = client.get("/settings/")
    assert response.status_code == 200
    return response.json()  # type: ignore[no-any-return]


def test_m33_c2_get_returns_every_section_from_the_config(client: TestClient) -> None:
    data = _settings(client)
    assert data["setup_complete"] is False
    assert data["company"]["name"] == "Harborline Analytics"
    assert data["brand"] == {"app_name": "Pitchwire", "logo_url": "", "accent": "blue"}
    assert data["targeting"]["fallback_category"] == "GENERAL_OPERATIONS"
    assert data["scoring"]["active_pack"]
    assert data["compliance"]["sender_region"] == "CA"
    assert all(r["summary"] for region in data["compliance"]["regions"] for r in region["rules"])


def test_m33_c1_a_saved_section_is_used_everywhere_the_config_is_read(client: TestClient) -> None:
    data = _settings(client)
    company = {**data["company"], "name": "Northwind Advisory", "tone": "Short and warm."}
    response = client.put("/settings/company", json=company)
    assert response.status_code == 200, response.text
    assert response.json()["company"]["name"] == "Northwind Advisory"
    assert loader.get_config().company.name == "Northwind Advisory"
    assert client.get("/config/public").json()["company"]["name"] == "Northwind Advisory"


def test_m33_c1_saved_settings_survive_a_restart(client: TestClient, db: Session) -> None:
    targeting = {**_settings(client)["targeting"], "job_titles": ["Returns Manager"]}
    assert client.put("/settings/targeting", json=targeting).status_code == 200
    loader.set_overrides({})  # what a fresh process starts with
    assert loader.get_config().signals.job_titles != ["Returns Manager"]
    workspace.apply_saved(db)  # what startup does
    assert loader.get_config().signals.job_titles == ["Returns Manager"]
    # Fields the dashboard doesn't edit keep their file values.
    assert loader.get_config().signals.search.max_age_days > 0


def test_m33_c2_an_invalid_section_is_rejected_and_nothing_is_stored(
    client: TestClient, db: Session
) -> None:
    data = _settings(client)
    bad = {**data["company"], "sender": {**data["company"]["sender"], "email": "nope"}}
    response = client.put("/settings/company", json=bad)
    assert response.status_code == 422
    assert "sender.email" in response.json()["detail"]
    assert db.query(models.WorkspaceSetting).count() == 0
    assert loader.get_config().company.sender.email != "nope"


def test_m33_c2_cross_file_checks_apply_to_saved_settings(client: TestClient) -> None:
    targeting = _settings(client)["targeting"]
    # Case studies point at these categories, so removing them all must fail.
    only_new = {
        **targeting,
        "categories": [{"key": "NEW_THING", "label": "New", "color": "teal", "keywords": []}],
        "fallback_category": "NEW_THING",
    }
    response = client.put("/settings/targeting", json=only_new)
    assert response.status_code == 422
    assert "signal_match" in response.json()["detail"]
    bad_colour = {**targeting}
    bad_colour["categories"] = [{**c, "color": "neon"} for c in targeting["categories"]]
    assert client.put("/settings/targeting", json=bad_colour).status_code == 422


def test_m64_c1_relevance_and_noise_gate_round_trip(client: TestClient, db: Session) -> None:
    """The dashboard can set the relevance toggle and noise-gate terms; a restart keeps them."""
    targeting = _settings(client)["targeting"]
    assert "relevance" in targeting and "noise_gate" in targeting
    edited = {
        **targeting,
        "relevance": {"min_description_matches": 1, "require_title_and_keywords": True},
        "noise_gate": {
            "staffing_agencies": ["Example Talent Co"],
            "recruiter_terms": ["on behalf of our client"],
        },
    }
    assert client.put("/settings/targeting", json=edited).status_code == 200
    loader.set_overrides({})
    workspace.apply_saved(db)  # what startup does
    signals = loader.get_config().signals
    assert signals.relevance.require_title_and_keywords is True
    assert signals.relevance.min_description_matches == 1
    assert list(signals.noise_gate.staffing_agencies) == ["Example Talent Co"]
    assert list(signals.noise_gate.recruiter_terms) == ["on behalf of our client"]


def test_m64_c2_unedited_noise_gate_parts_survive(client: TestClient, db: Session) -> None:
    """Saving targeting keeps noise-gate parts the dashboard never shows (domain_patterns etc.)."""
    before = loader.get_config().signals.noise_gate
    targeting = _settings(client)["targeting"]
    edited = {
        **targeting,
        "noise_gate": {"staffing_agencies": ["New Agency"], "recruiter_terms": []},
    }
    assert client.put("/settings/targeting", json=edited).status_code == 200
    loader.set_overrides({})
    workspace.apply_saved(db)
    after = loader.get_config().signals.noise_gate
    assert list(after.domain_patterns) == list(before.domain_patterns)
    assert after.llm_layer.model_dump() == before.llm_layer.model_dump()
    assert list(after.staffing_agencies) == ["New Agency"]


def test_m33_c2_compliance_cannot_be_changed(client: TestClient) -> None:
    assert client.put("/settings/compliance", json={"regions": {}}).status_code == 404
    assert client.put("/settings/setup", json={"complete": True}).status_code == 404
    with pytest.raises(ConfigError, match="compliance.yaml"):
        loader.load_config(loader.config_path(), {"compliance.yaml": {"regions": {}}})


def test_m33_c3_brand_is_validated(client: TestClient) -> None:
    good = {
        "app_name": "Harbor Growth",
        "logo_url": "data:image/png;base64,iVBORw0KGgo=",
        "accent": "teal",
    }
    response = client.put("/settings/brand", json=good)
    assert response.status_code == 200
    assert response.json()["brand"] == good
    assert client.put("/settings/brand", json={**good, "accent": "neon"}).status_code == 422
    assert client.put("/settings/brand", json={**good, "app_name": ""}).status_code == 422
    script = "javascript:alert(1)"
    assert client.put("/settings/brand", json={**good, "logo_url": script}).status_code == 422
    huge = "data:image/png;base64," + "A" * 1_500_000
    assert client.put("/settings/brand", json={**good, "logo_url": huge}).status_code == 422


def test_m33_c2_scoring_edits_keep_the_fields_the_dashboard_does_not_show(
    client: TestClient,
) -> None:
    scoring = _settings(client)["scoring"]
    pack = scoring["packs"][0]
    pack["dimensions"][0]["label"] = "Data plumbing"
    pack["tiers"][0]["label"] = "Starting out"
    response = client.put("/settings/scoring", json=scoring)
    assert response.status_code == 200, response.text
    active = loader.get_config().scoring.packs[0]
    assert active.dimensions[0].label == "Data plumbing"
    assert active.gap_threshold is not None
    unknown = {**scoring, "packs": [{**pack, "id": "made_up"}]}
    assert client.put("/settings/scoring", json=unknown).status_code == 422


def test_m33_c2_setup_complete_is_remembered(client: TestClient) -> None:
    assert client.post("/settings/setup-complete").json()["setup_complete"] is True
    assert _settings(client)["setup_complete"] is True


def test_m33_c1_saved_settings_that_no_longer_fit_fail_loudly(
    client: TestClient, db: Session
) -> None:
    data = _settings(client)
    assert (
        client.put("/settings/company", json={**data["company"], "region": "CA"}).status_code == 200
    )
    row = db.get(models.WorkspaceSetting, (1, "company"))
    assert row is not None
    row.value = '{"company.yaml": {"region": "ZZ"}}'
    db.commit()
    with pytest.raises(ConfigError, match=r"Saved settings \(company\).*cli.settings reset"):
        workspace.apply_saved(db)


def test_m33_c3_export_and_reset(client: TestClient, db: Session, tmp_path: Path) -> None:
    from cli import settings as settings_cli

    data = _settings(client)
    client.put("/settings/company", json={**data["company"], "name": "Northwind Advisory"})
    out = tmp_path / "exported"
    settings_cli.export(db, out)
    assert sorted(p.name for p in out.iterdir()) == sorted(loader.FILES)
    exported = loader.load_config(out)
    assert exported.company.name == "Northwind Advisory"
    assert exported.compliance == loader.get_config().compliance

    settings_cli.reset_section(db, "company")
    assert loader.get_config().company.name == "Harborline Analytics"
