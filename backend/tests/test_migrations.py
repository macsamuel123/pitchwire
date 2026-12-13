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
