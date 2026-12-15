"""M11: pluggable scoring packs."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest
from conftest import REPO_ROOT
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from fakes.llm import fake_llm
from services import budget, scorer

BACKEND = REPO_ROOT / "backend"


def _lead(db: Session, **fields) -> models.Lead:  # type: ignore[no-untyped-def]
    values = {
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


def _score(db: Session, lead: models.Lead, pack=None):  # type: ignore[no-untyped-def]
    with budget.run_scope("api:test_scoring"):
        return scorer.score(db, lead, pack)


def _stage(db: Session, lead_id: int) -> models.LeadStage:
    return db.execute(
        select(models.LeadStage).where(
            models.LeadStage.lead_id == lead_id, models.LeadStage.stage == "scoring"
        )
    ).scalar_one()


# ── M11-C3: one call, every rubric, clamped, weighted total ───────────────────


def test_prompt_contains_every_rubric_and_one_call_is_made_M11_C3(db: Session, config) -> None:  # type: ignore[no-untyped-def]
    lead = _lead(db)
    _score(db, lead)
    calls = [c for c in fake_llm.calls if c["feature"] == "scoring"]
    assert len(calls) == 1
    pack = config.scoring.active()
    for dimension in pack.dimensions:
        assert f'"{dimension.key}"' in calls[0]["prompt"]
        assert dimension.label in calls[0]["prompt"]
    assert "{{" not in calls[0]["prompt"], "rubric templates are rendered"
    assert config.company.name in calls[0]["prompt"]


def test_scores_are_stored_with_total_and_tier_M11_C3(db: Session, config) -> None:  # type: ignore[no-untyped-def]
    lead = _lead(db)
    row = _score(db, lead)
    pack = config.scoring.active()
    # The fake scores the dimensions 1, 2, 3, 4, 5 in config order.
    assert row.pack_id == pack.id
    assert list(row.dimension_scores.values()) == [1, 2, 3, 4, 5]
    expected = round(
        100 * sum(d.weight * (row.dimension_scores[d.key] - 1) / 4 for d in pack.dimensions)
    )
    assert row.total == expected
    assert isinstance(row.total, int) and 0 <= row.total <= 100
    assert row.tier == scorer.tier_for(row.total, pack)
    assert _stage(db, lead.id).status == "done"


def test_out_of_range_scores_are_clamped_M11_C3(db: Session, config) -> None:  # type: ignore[no-untyped-def]
    pack = config.scoring.active()
    reply = {d.key: 99 for d in pack.dimensions}
    reply[pack.dimensions[0].key] = -4
    fake_llm.overrides["scoring"] = "Here you go:\n" + json.dumps(reply)
    row = _score(db, _lead(db))
    assert row.dimension_scores[pack.dimensions[0].key] == pack.scale.min
    assert row.dimension_scores[pack.dimensions[1].key] == pack.scale.max


def test_total_formula_and_tiers_M11_C3(config) -> None:  # type: ignore[no-untyped-def]
    pack = config.scoring.active()
    lowest = {d.key: pack.scale.min for d in pack.dimensions}
    highest = {d.key: pack.scale.max for d in pack.dimensions}
    assert scorer.total_for(lowest, pack) == 0
    assert scorer.total_for(highest, pack) == 100
    assert scorer.tier_for(0, pack) == min(pack.tiers, key=lambda t: t.min_total).label
    assert scorer.tier_for(100, pack) == max(pack.tiers, key=lambda t: t.min_total).label


def test_rescoring_replaces_the_row_M11_C3(db: Session) -> None:
    lead = _lead(db)
    _score(db, lead)
    _score(db, lead)
    assert len(db.execute(select(models.LeadScore)).scalars().all()) == 1


# ── M11-C4: a bad reply stores nothing and does not raise ─────────────────────


@pytest.mark.parametrize(
    "reply",
    ["not json at all", "[1, 2, 3]", '{"data_integration": 3}', '{"data_integration": "high"}'],
)
def test_bad_reply_stores_nothing_and_marks_the_stage_failed_M11_C4(
    db: Session, reply: str
) -> None:
    fake_llm.overrides["scoring"] = reply
    lead = _lead(db)
    assert _score(db, lead) is None
    assert db.execute(select(models.LeadScore)).first() is None
    stage = _stage(db, lead.id)
    assert stage.status == "failed"
    assert stage.error


def test_failed_scoring_over_the_api_returns_200_unscored_M11_C4(
    client: TestClient, db: Session
) -> None:
    fake_llm.overrides["scoring"] = "{oops"
    lead = _lead(db)
    response = client.post(f"/leads/{lead.id}/score")
    assert response.status_code == 200, response.text
    assert response.json()["score"] is None


# ── M11-C5: the pack comes from config ────────────────────────────────────────


def test_other_config_uses_its_own_pack_M11_C5(db: Session, config_override) -> None:  # type: ignore[no-untyped-def]
    demo_row = _score(db, _lead(db))
    acme = config_override("acme_legal_ops")
    acme_row = _score(db, _lead(db, company_name="Other Co"))
    assert demo_row.pack_id != acme_row.pack_id == acme.scoring.active_pack
    assert set(acme_row.dimension_scores) == {d.key for d in acme.scoring.active().dimensions}
    assert set(acme_row.dimension_scores).isdisjoint(demo_row.dimension_scores)


def test_switching_the_active_pack_M11_C5(db: Session, config) -> None:  # type: ignore[no-untyped-def]
    other = next(p for p in config.scoring.packs if p.id == "vendor_data_platform")
    row = _score(db, _lead(db), other)
    assert row.pack_id == "vendor_data_platform"
    assert set(row.dimension_scores) == {d.key for d in other.dimensions}


# ── M11-C6: API shape; gap text only from config ──────────────────────────────


def test_lead_detail_has_the_score_breakdown_M11_C6(
    client: TestClient, db: Session, config
) -> None:  # type: ignore[no-untyped-def]
    lead = _lead(db)
    assert client.get(f"/leads/{lead.id}").json()["score"] is None

    score = client.post(f"/leads/{lead.id}/score").json()["score"]
    pack = config.scoring.active()
    assert score["pack_id"] == pack.id
    assert score["pack_name"] == pack.name
    assert [d["key"] for d in score["dimensions"]] == [d.key for d in pack.dimensions]
    assert [d["label"] for d in score["dimensions"]] == [d.label for d in pack.dimensions]
    assert score["tier"] in {t.label for t in pack.tiers}
    low = [d["key"] for d in score["dimensions"] if d["score"] < pack.gap_threshold]
    assert low, "the fake gives the first dimension the lowest score"
    assert [g["key"] for g in score["gaps"]] == low
    for gap in score["gaps"]:
        assert gap["recommendation"] == pack.gap_recommendations[gap["key"]]
    assert client.get(f"/leads/{lead.id}").json()["score"] == score


def test_gap_text_lives_only_in_config_M11_C6(config) -> None:  # type: ignore[no-untyped-def]
    texts = [t for p in config.scoring.packs for t in p.gap_recommendations.values()]
    for path in [*BACKEND.rglob("*.py"), *BACKEND.joinpath("prompts").glob("*.j2")]:
        if ".venv" in path.parts or "tests" in path.parts:
            continue
        source = path.read_text(encoding="utf-8")
        for text in texts:
            assert text not in source, (path, text)


def test_score_route_requires_the_token_M11_C6(client: TestClient, db: Session) -> None:
    lead = _lead(db)
    response = client.post(
        f"/leads/{lead.id}/score", headers={"Authorization": "Bearer wrong-token-" + "x" * 40}
    )
    assert response.status_code == 401


# ── M11-C7: no enums or unions of dimension keys ──────────────────────────────


def test_no_enum_or_union_holds_dimension_keys_M11_C7(config) -> None:  # type: ignore[no-untyped-def]
    keys = {d.key for p in config.scoring.packs for d in p.dimensions}
    python_files = [BACKEND / "models.py", BACKEND / "schemas.py"]
    python_files += sorted((BACKEND / "services").rglob("*.py"))
    for path in python_files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and any(
                isinstance(b, (ast.Name, ast.Attribute)) and "Enum" in ast.unparse(b)
                for b in node.bases
            ):
                body = ast.unparse(node)
                assert not any(k in body for k in keys), (path, node.name)
            if isinstance(node, ast.Subscript) and "Literal" in ast.unparse(node.value):
                literal = ast.unparse(node)
                assert not any(f"'{k}'" in literal for k in keys), (path, literal)

    types_ts = (REPO_ROOT / "frontend/lib/types.ts").read_text(encoding="utf-8")
    for union in re.findall(r"=\s*((?:\s*\|?\s*['\"][^'\"]+['\"])+)", types_ts):
        assert not any(f'"{k}"' in union or f"'{k}'" in union for k in keys), union


def test_old_scorers_are_gone_M11_C7() -> None:
    for name in ["ai_readiness_scorer.py", "maturity_assessor.py"]:
        assert not (BACKEND / "services" / name).exists()
    assert not (BACKEND / "routers" / "assessments.py").exists()
    assert not Path(BACKEND / "models.py").read_text().count("readiness")
