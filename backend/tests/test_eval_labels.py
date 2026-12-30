"""M65 backend: eval labels saved from the lead page, read back, and used by the harness."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from services import eval_harness, eval_labels


def _lead(db: Session, **fields: object) -> models.Lead:
    values: dict[str, object] = {
        "company_name": "Riverbend Foods Distribution",
        "job_title": "Warehouse Operations Analyst",
        "raw_jd": "We rebuild pick-accuracy reports by hand every Monday.",
        "status": "DRAFT",
    }
    values.update(fields)
    lead = models.Lead(**values)
    db.add(lead)
    db.commit()
    return lead


def test_m65_c4_label_saves_and_detail_returns_it(client: TestClient, db: Session) -> None:
    lead = _lead(db)
    body = {"expected_tier": "Developing", "expected_signal": "WAREHOUSE_ANALYTICS"}
    res = client.post(f"/leads/{lead.id}/eval-label", json=body)
    assert res.status_code == 200
    assert res.json()["eval_label"] == body
    # And it comes back on a fresh detail fetch.
    assert client.get(f"/leads/{lead.id}").json()["eval_label"] == body


def test_m65_c4_label_can_be_updated(client: TestClient, db: Session) -> None:
    lead = _lead(db)
    client.post(
        f"/leads/{lead.id}/eval-label",
        json={"expected_tier": "Early", "expected_signal": "WAREHOUSE_ANALYTICS"},
    )
    res = client.post(
        f"/leads/{lead.id}/eval-label",
        json={"expected_tier": "Established", "expected_signal": "DEMAND_FORECASTING"},
    )
    assert res.json()["eval_label"] == {
        "expected_tier": "Established",
        "expected_signal": "DEMAND_FORECASTING",
    }
    assert db.query(models.EvalLabel).count() == 1  # updated, not duplicated


def test_m65_c5_a_label_the_config_cant_produce_is_rejected(
    client: TestClient, db: Session
) -> None:
    lead = _lead(db)
    bad_tier = client.post(
        f"/leads/{lead.id}/eval-label",
        json={"expected_tier": "Platinum", "expected_signal": "WAREHOUSE_ANALYTICS"},
    )
    assert bad_tier.status_code == 422
    assert "expected_tier" in bad_tier.json()["detail"]
    bad_signal = client.post(
        f"/leads/{lead.id}/eval-label",
        json={"expected_tier": "Early", "expected_signal": "NONSENSE"},
    )
    assert bad_signal.status_code == 422
    assert db.query(models.EvalLabel).count() == 0


def test_m65_c6_harness_reads_dashboard_labels(client: TestClient, db: Session) -> None:
    """A label joined to its lead becomes an eval lead for the harness, next to the config file."""
    lead = _lead(db, company_name="Northwind Cold Chain", job_title="Warehouse Analytics Lead")
    client.post(
        f"/leads/{lead.id}/eval-label",
        json={"expected_tier": "Developing", "expected_signal": "WAREHOUSE_ANALYTICS"},
    )
    config = get_config()
    from_db = eval_labels.as_eval_leads(db, config)
    assert [lead_.id for lead_ in from_db] == [f"lead-{lead.id}"]
    assert from_db[0].expected_tier == "Developing"
    # The harness combines file leads with the dashboard ones.
    combined = eval_harness.eval_leads(config, db)
    assert len(combined) == len(config.eval_leads) + 1
