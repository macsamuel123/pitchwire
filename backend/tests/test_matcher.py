"""M10: case studies seeded from config, embedded, and matched to leads."""

from __future__ import annotations

import logging
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

import models
from consultancy import seed
from fakes.llm import fake_embeddings, fake_llm
from services import budget, matcher

DIMS = 1536


def one_hot(i: int, weight: float = 1.0) -> list[float]:
    vector = [0.0] * DIMS
    vector[i] = weight
    return vector


def blend(*parts: tuple[int, float]) -> list[float]:
    vector = [0.0] * DIMS
    for i, weight in parts:
        vector[i] = weight
    return vector


def _seed(db: Session) -> seed.SeedResult:
    with budget.run_scope("cli:seed"):
        return seed.seed(db)


def _count(db: Session) -> int:
    return db.execute(select(func.count(models.Capability.id))).scalar_one()


def _by_ext(db: Session) -> dict[str, models.Capability]:
    rows = db.execute(select(models.Capability)).scalars()
    return {row.external_id: row for row in rows if row.external_id}


# ── M10-C1: idempotent upsert ─────────────────────────────────────────────────


def test_seed_twice_keeps_the_row_count_M10_C1(db: Session, config) -> None:  # type: ignore[no-untyped-def]
    first = _seed(db)
    assert (first.created, first.updated, first.removed) == (len(config.case_studies), 0, 0)
    count = _count(db)
    second = _seed(db)
    assert (second.created, second.updated) == (0, len(config.case_studies))
    assert _count(db) == count == len(config.case_studies)


def test_seed_maps_case_study_fields_M10_C1(db: Session, config) -> None:  # type: ignore[no-untyped-def]
    _seed(db)
    study = config.case_studies[0]
    row = _by_ext(db)[study.id]
    assert row.asset_name == study.title
    assert row.outcome == study.outcome
    assert row.url == study.url
    assert row.signal_match == study.signal_match
    assert row.tech_tags == study.tags


def test_seed_keeps_capabilities_added_in_the_ui_M10_C1(db: Session) -> None:
    db.add(models.Capability(asset_name="Added by hand", asset_type="dashboard"))
    db.commit()
    _seed(db)
    assert "Added by hand" in {
        c.asset_name for c in db.execute(select(models.Capability)).scalars()
    }


def test_seed_scripts_are_replaced_M10_C1() -> None:
    from conftest import REPO_ROOT

    assert not (REPO_ROOT / "backend" / "seed_capabilities.py").exists()
    assert not (REPO_ROOT / "capabilities").exists()
    assert "python -m consultancy.seed" in (REPO_ROOT / "Makefile").read_text().replace(
        "$(PYTHON)", "python"
    )


# ── M10-C2: embeddings only with a key or fakes ───────────────────────────────


def test_seed_embeds_with_fake_providers_M10_C2(db: Session, config) -> None:  # type: ignore[no-untyped-def]
    result = _seed(db)
    assert result.embedded == len(config.case_studies)
    assert all(row.vector_embedding is not None for row in _by_ext(db).values())
    usage = db.execute(select(models.LlmUsage)).scalars().all()
    assert [(u.feature, u.model) for u in usage] == [("seed_embeddings", "text-embedding-3-small")]


def test_seed_without_key_skips_embeddings_and_logs_once_M10_C2(
    db: Session, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with caplog.at_level(logging.INFO, logger="consultancy.seed"):
        result = _seed(db)
    assert result.embedded == 0
    assert all(row.vector_embedding is None for row in _by_ext(db).values())
    assert fake_embeddings.calls == []
    lines = [r for r in caplog.records if r.name == "consultancy.seed"]
    assert len(lines) == 1 and "without embeddings" in lines[0].getMessage()


def test_seed_with_openai_key_embeds_M10_C2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert seed.embeddings_enabled()


# ── M10-C3: ranking ───────────────────────────────────────────────────────────


def _capability(db: Session, ext: str, signals: list[str], tags: list[str], vector=None):  # type: ignore[no-untyped-def]
    cap = models.Capability(
        asset_name=f"Case {ext}",
        external_id=ext,
        asset_type="case_study",
        signal_match=signals,
        tech_tags=tags,
        vector_embedding=vector,
    )
    db.add(cap)
    db.commit()
    return cap


def _lead(signal: str, vector=None, **fields):  # type: ignore[no-untyped-def]
    """A transient lead: signal keys from config are strings until M12 replaces the enum."""
    lead = models.Lead(
        id=999,
        company_name="Riverbend Foods Distribution",
        job_title=fields.get("job_title", "Analyst"),
        tech_stack=fields.get("tech_stack", []),
        pain_point_summary=fields.get("pain_point_summary"),
    )
    lead.signal_category = signal  # type: ignore[assignment]
    lead.jd_embedding = vector
    return lead


def test_signal_matches_rank_first_then_cosine_M10_C3(db: Session) -> None:
    _capability(db, "close", ["OTHER"], [], one_hot(0))  # most similar, wrong signal
    _capability(db, "signal-far", ["WAREHOUSE_ANALYTICS"], [], one_hot(2))
    _capability(db, "signal-near", ["WAREHOUSE_ANALYTICS"], [], blend((0, 0.6), (2, 0.8)))
    _capability(db, "far", ["OTHER"], [], one_hot(3))

    ranked = matcher.rank(db, _lead("WAREHOUSE_ANALYTICS", one_hot(0)))

    assert [m.capability.external_id for m in ranked] == ["signal-near", "signal-far", "close"]
    assert [m.rank for m in ranked] == [1, 2, 3]  # demo config: top_n = 3
    assert [m.similarity_milli for m in ranked] == [600, 0, 1000]
    assert all(isinstance(m.similarity_milli, int) for m in ranked)


def test_matches_are_stored_and_replaced_M10_C3(db: Session) -> None:
    for i in range(4):
        _capability(db, f"c{i}", [], [], one_hot(i))
    lead = models.Lead(company_name="X", job_title="Y", jd_embedding=one_hot(1))
    db.add(lead)
    db.commit()

    matcher.match(db, lead)
    matcher.match(db, lead)

    stored = matcher.stored(db, lead.id)
    assert [(m.rank, m.capability.external_id, m.similarity_milli) for m in stored][0] == (
        1,
        "c1",
        1000,
    )
    assert len(stored) == 3


def test_tag_overlap_without_embeddings_M10_C3(db: Session) -> None:
    _capability(db, "wms", [], ["WMS", "pick accuracy", "dashboards"])
    _capability(db, "tms", [], ["TMS", "carrier performance"])
    _capability(db, "none", [], ["forecasting"])

    ranked = matcher.rank(
        db,
        _lead(
            "UNKNOWN",
            job_title="Warehouse analyst",
            tech_stack=["WMS", "SQL"],
            pain_point_summary="Pick accuracy is tracked by hand in dashboards nobody trusts.",
        ),
    )
    # Ties (no tags matched) fall back to the order the rows were added.
    assert [m.capability.external_id for m in ranked] == ["wms", "tms", "none"]
    assert ranked[0].similarity_milli == 1000
    assert ranked[1].similarity_milli == ranked[2].similarity_milli == 0


def test_no_case_studies_no_matches_M10_C3(db: Session) -> None:
    assert matcher.rank(db, _lead("X", one_hot(0))) == []


@pytest.fixture
def pg_session(postgres: Engine) -> Iterator[Session]:
    with Session(postgres) as session:
        yield session


@pytest.mark.postgres
def test_cosine_ranking_uses_pgvector_on_postgres_M10_C3(pg_session: Session) -> None:
    _capability(pg_session, "close", ["OTHER"], [], one_hot(0))
    _capability(pg_session, "signal-far", ["WAREHOUSE_ANALYTICS"], [], one_hot(2))
    _capability(pg_session, "signal-near", ["WAREHOUSE_ANALYTICS"], [], blend((0, 0.6), (2, 0.8)))
    _capability(pg_session, "far", ["OTHER"], [], one_hot(3))

    ranked = matcher.rank(pg_session, _lead("WAREHOUSE_ANALYTICS", one_hot(0)))

    assert pg_session.get_bind().dialect.name == "postgresql"
    assert [m.capability.external_id for m in ranked] == ["signal-near", "signal-far", "close"]
    assert [m.similarity_milli for m in ranked] == [600, 0, 1000]


# ── M10-C4: API and pitch ─────────────────────────────────────────────────────


def test_lead_detail_returns_matches_and_pitch_uses_them_M10_C4(
    client: TestClient, db: Session
) -> None:
    _seed(db)
    response = client.post(
        "/leads/",
        json={
            "company_name": "Riverbend Foods Distribution",
            "job_title": "Warehouse Operations Analyst",
            "tech_stack": ["WMS"],
            "raw_jd": "We track pick accuracy across three warehouses in spreadsheets.",
        },
    )
    assert response.status_code == 201, response.text
    lead_id = response.json()["id"]

    detail = client.get(f"/leads/{lead_id}").json()
    matches = detail["case_study_matches"]
    assert [m["rank"] for m in matches] == [1, 2, 3]
    assert all(isinstance(m["similarity_milli"], int) for m in matches)
    assert all(m["title"] and m["url"].startswith("https://harborline.example/") for m in matches)

    assert client.post(f"/media/leads/{lead_id}/generate-pitch", json={}).status_code == 200
    prompt = fake_llm.calls[-1]["prompt"]
    assert fake_llm.calls[-1]["feature"] == "pitch"
    assert matches[0]["title"] in prompt


# ── M10-C5: switching config ──────────────────────────────────────────────────


def test_seed_follows_the_active_config_M10_C5(db: Session, config_override) -> None:  # type: ignore[no-untyped-def]
    _seed(db)
    assert len(_by_ext(db)) == 5
    acme = config_override("acme_legal_ops")

    result = _seed(db)

    assert set(_by_ext(db)) == {s.id for s in acme.case_studies}
    assert result.removed == 5
    assert _count(db) == len(acme.case_studies)
