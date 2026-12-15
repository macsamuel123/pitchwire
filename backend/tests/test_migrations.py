"""M2-C6 and M2-C7: every migration upgrades, downgrades and upgrades again."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import downgrade, migrate
from sqlalchemy import Engine, create_engine, inspect

USAGE_TABLES = {
    "runs": {"id", "name", "session_id", "status"},
    "llm_usage": {
        "run_id",
        "feature",
        "model",
        "input_tokens",
        "output_tokens",
        "cost_micros",
        "created_at",
    },
    "api_usage": {"run_id", "provider", "feature", "created_at"},
}


def _assert_usage_tables(engine: Engine) -> None:
    inspector = inspect(engine)
    for table, columns in USAGE_TABLES.items():
        found = {column["name"] for column in inspector.get_columns(table)}
        assert columns <= found, (table, columns - found)
    cost = next(c for c in inspector.get_columns("llm_usage") if c["name"] == "cost_micros")
    assert "INT" in str(cost["type"]).upper()


def _roundtrip(url: str) -> None:
    migrate(url)
    engine = create_engine(url)
    try:
        _assert_usage_tables(engine)
        downgrade(url)
        assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
        migrate(url)
        _assert_usage_tables(engine)
    finally:
        engine.dispose()


def test_migrations_roundtrip_sqlite_M2_C7(tmp_path: Path) -> None:
    _roundtrip(f"sqlite:///{tmp_path / 'roundtrip.db'}")


@pytest.mark.postgres
def test_migrations_roundtrip_postgres_M2_C7(postgres: Engine) -> None:
    url = postgres.url.render_as_string(hide_password=False)
    downgrade(url)
    _roundtrip(url)


# ── M11-C2: 007 drops the old score data and adds lead_scores / lead_stages ───


def _seeded_roundtrip_007(url: str) -> None:
    from datetime import datetime, timezone

    from sqlalchemy import text

    migrate(url, "006")
    engine = create_engine(url)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO leads (id, company_name, job_title, status, "
                    "ai_readiness_score, data_maturity_score, created_at, updated_at) "
                    "VALUES (1, 'Seed Co', 'Analyst', 'DRAFT', 61.5, 3.2, :now, :now)"
                ),
                {"now": now},
            )
            conn.execute(
                text(
                    "INSERT INTO ai_readiness_scores (lead_id, dimension_scores, overall_score, "
                    "scored_at) VALUES (1, '{}', 61.5, :now)"
                ),
                {"now": now},
            )

        migrate(url, "007")
        inspector = inspect(engine)
        lead_columns = {c["name"] for c in inspector.get_columns("leads")}
        assert not {"ai_readiness_score", "data_maturity_score"} & lead_columns
        assert {"lead_scores", "lead_stages"} <= set(inspector.get_table_names())
        assert not {"ai_readiness_scores", "maturity_assessments"} & set(
            inspector.get_table_names()
        )
        with engine.begin() as conn:
            assert conn.execute(text("SELECT company_name FROM leads")).scalar() == "Seed Co"
            conn.execute(
                text(
                    "INSERT INTO lead_scores (lead_id, pack_id, dimension_scores, total, tier, "
                    "scored_at) VALUES (1, 'p', '{\"a\": 3}', 50, 'Mid', :now)"
                ),
                {"now": now},
            )
            conn.execute(
                text(
                    "INSERT INTO lead_stages (lead_id, stage, status, updated_at) "
                    "VALUES (1, 'scoring', 'done', :now)"
                ),
                {"now": now},
            )

        downgrade(url, "006")
        inspector = inspect(engine)
        assert {"ai_readiness_scores", "maturity_assessments"} <= set(inspector.get_table_names())
        assert not {"lead_scores", "lead_stages"} & set(inspector.get_table_names())
        with engine.begin() as conn:
            row = conn.execute(text("SELECT company_name, ai_readiness_score FROM leads")).one()
            assert row == ("Seed Co", None), "old scores were discarded; the lead is kept"
            assert conn.execute(text("SELECT count(*) FROM ai_readiness_scores")).scalar() == 0
        migrate(url)
    finally:
        engine.dispose()


def test_007_seeded_roundtrip_sqlite_M11_C2(tmp_path: Path) -> None:
    _seeded_roundtrip_007(f"sqlite:///{tmp_path / 'seeded.db'}")


@pytest.mark.postgres
def test_007_seeded_roundtrip_postgres_M11_C2(postgres: Engine) -> None:
    url = postgres.url.render_as_string(hide_password=False)
    downgrade(url)
    _seeded_roundtrip_007(url)
