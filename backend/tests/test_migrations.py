"""M2-C6 and M2-C7: every migration upgrades, downgrades and upgrades again."""

from __future__ import annotations

from pathlib import Path
from typing import Any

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


# ── M12-C1: 008 keeps signal strings and maps new keys back on downgrade ──────


def _pairs(rows: Any) -> dict[Any, Any]:
    return {row[0]: row[1] for row in rows}


def _seeded_roundtrip_008(url: str) -> None:
    from datetime import datetime

    from sqlalchemy import text

    migrate(url, "007")
    engine = create_engine(url)
    now = datetime(2026, 12, 1)
    insert = text(
        "INSERT INTO leads (id, company_name, job_title, job_url, status, signal_category, "
        "created_at, updated_at) VALUES (:id, :company, 'Analyst', :url, 'DRAFT', :signal, "
        ":now, :now)"
    )
    try:
        with engine.begin() as conn:
            conn.execute(
                insert,
                {
                    "id": 1,
                    "company": "Old Co",
                    "url": "https://jobs.example/1",
                    "signal": "IOT_EDGE",
                    "now": now,
                },
            )
            # Same company and URL as lead 1, written differently: the backfill keeps lead 1's key.
            conn.execute(
                insert,
                {
                    "id": 2,
                    "company": "Old Co, Inc.",
                    "url": "https://jobs.example/1/",
                    "signal": None,
                    "now": now,
                },
            )

        migrate(url, "008")
        with engine.begin() as conn:
            conn.execute(
                insert,
                {
                    "id": 3,
                    "company": "New Co",
                    "url": None,
                    "signal": "WAREHOUSE_ANALYTICS",
                    "now": now,
                },
            )
            rows = _pairs(conn.execute(text("SELECT id, signal_category FROM leads")).all())
            assert rows == {1: "IOT_EDGE", 2: None, 3: "WAREHOUSE_ANALYTICS"}
            keys = _pairs(conn.execute(text("SELECT id, dedupe_key FROM leads")).all())
            assert keys == {1: "old|https://jobs.example/1", 2: None, 3: None}
        assert {"search_query_overrides", "noise_gate_log", "blacklist"} <= set(
            inspect(engine).get_table_names()
        )

        downgrade(url, "007")
        with engine.begin() as conn:
            rows = _pairs(conn.execute(text("SELECT id, signal_category FROM leads")).all())
        assert rows[1] == "IOT_EDGE", "an old enum value is preserved"
        assert rows[3] == "GENERAL_MSFT", "a new key maps to the declared fallback"
        assert "dedupe_key" not in {c["name"] for c in inspect(engine).get_columns("leads")}
        migrate(url)
    finally:
        engine.dispose()


def test_008_seeded_roundtrip_sqlite_M12_C1(tmp_path: Path) -> None:
    _seeded_roundtrip_008(f"sqlite:///{tmp_path / 'seeded.db'}")


@pytest.mark.postgres
def test_008_seeded_roundtrip_postgres_M12_C1(postgres: Engine) -> None:
    url = postgres.url.render_as_string(hide_password=False)
    downgrade(url)
    _seeded_roundtrip_008(url)


# ── M13-C4: the scrub changed only comments and strings ───────────────────────


def test_schema_at_008_matches_the_snapshot_M13_C4(tmp_path: Path) -> None:
    """The snapshot was taken before the scrub; migrations may change only text, not schema."""
    import json

    from schema_snapshot import reflect

    url = f"sqlite:///{tmp_path / 'snap.db'}"
    migrate(url, "008")
    snapshot = json.loads(
        (Path(__file__).parent / "fixtures" / "schema_at_008.json").read_text(encoding="utf-8")
    )
    assert reflect(url) == snapshot


# ── 027/028: tender deadline added then removed; rows survive both ways ───────


def _seeded_roundtrip_028(url: str) -> None:
    from sqlalchemy import text

    migrate(url, "027")
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO company_signals (workspace_id, company_name, company_key, kind,"
                    " headline, summary, source, occurred_at, deadline, strength, dedupe_key,"
                    " status, created_at) VALUES (1, 'Example Buyer', 'example buyer',"
                    " 'funding', 'Raised', '', 'test', '2026-12-01 00:00:00+00:00',"
                    " '2027-01-15 12:00:00+00:00', 60, 'k1', 'new', '2026-12-01 00:00:00+00:00')"
                )
            )
        migrate(url)
        cols = {c["name"] for c in inspect(engine).get_columns("company_signals")}
        assert "deadline" not in cols
        with engine.begin() as conn:
            assert conn.execute(text("SELECT count(*) FROM company_signals")).scalar() == 1
        downgrade(url, "027")
        with engine.begin() as conn:
            assert conn.execute(text("SELECT deadline FROM company_signals")).scalar() is None
    finally:
        engine.dispose()


def test_028_seeded_roundtrip_sqlite(tmp_path: Path) -> None:
    _seeded_roundtrip_028(f"sqlite:///{tmp_path / 'seeded.db'}")


@pytest.mark.postgres
def test_028_seeded_roundtrip_postgres(postgres: Engine) -> None:
    url = postgres.url.render_as_string(hide_password=False)
    downgrade(url)
    _seeded_roundtrip_028(url)


# ── M51: 029 adds engager details and LinkedIn messages; downgrade drops only those ──


def _seeded_roundtrip_029(url: str) -> None:
    from sqlalchemy import text

    migrate(url)
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO company_signals (workspace_id, company_name, company_key, kind,"
                    " headline, summary, source, occurred_at, person_name, strength, dedupe_key,"
                    " status, created_at) VALUES (1, 'Example Co', 'example co',"
                    " 'post_engagement', 'A liked your post', '', 'engagers',"
                    " '2026-12-01 00:00:00+00:00', 'A Person', 55, 'k1', 'new',"
                    " '2026-12-01 00:00:00+00:00')"
                )
            )
        downgrade(url, "028")
        insp = inspect(engine)
        assert "person_name" not in {c["name"] for c in insp.get_columns("company_signals")}
        assert "linkedin_dms" not in insp.get_table_names()
        assert "webhook_tokens" not in insp.get_table_names()
        with engine.begin() as conn:
            assert conn.execute(text("SELECT count(*) FROM company_signals")).scalar() == 1
        migrate(url)
        with engine.begin() as conn:
            assert conn.execute(text("SELECT person_name FROM company_signals")).scalar() is None
    finally:
        engine.dispose()


def test_029_seeded_roundtrip_sqlite_M51_C2(tmp_path: Path) -> None:
    _seeded_roundtrip_029(f"sqlite:///{tmp_path / 'seeded.db'}")


@pytest.mark.postgres
def test_029_seeded_roundtrip_postgres_M51_C2(postgres: Engine) -> None:
    url = postgres.url.render_as_string(hide_password=False)
    downgrade(url)
    _seeded_roundtrip_029(url)


# ── M55: 030 adds routing columns and guard_events; downgrade drops only those ──


def _seeded_roundtrip_030(url: str) -> None:
    from sqlalchemy import text

    migrate(url)
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO runs (workspace_id, name, session_id, status, created_at)"
                    " VALUES (1, 'api:test', 's1', 'ok', '2026-12-01 00:00:00+00:00')"
                )
            )
            run_id = conn.execute(text("SELECT id FROM runs")).scalar()
            conn.execute(
                text(
                    "INSERT INTO llm_usage (workspace_id, run_id, feature, model, input_tokens,"
                    " output_tokens, cost_micros, created_at, tier, route_reason) VALUES"
                    " (1, :run, 'pitch', 'm', 1, 1, 5, '2026-12-01 00:00:00+00:00',"
                    " 'default', 'writes text a person sends')"
                ),
                {"run": run_id},
            )
        downgrade(url, "029")
        insp = inspect(engine)
        assert "tier" not in {c["name"] for c in insp.get_columns("llm_usage")}
        assert "guard_events" not in insp.get_table_names()
        with engine.begin() as conn:
            assert conn.execute(text("SELECT count(*) FROM llm_usage")).scalar() == 1
        migrate(url)
        with engine.begin() as conn:
            assert conn.execute(text("SELECT tier FROM llm_usage")).scalar() is None
    finally:
        engine.dispose()


def test_030_seeded_roundtrip_sqlite_M55_C1(tmp_path: Path) -> None:
    _seeded_roundtrip_030(f"sqlite:///{tmp_path / 'seeded.db'}")


@pytest.mark.postgres
def test_030_seeded_roundtrip_postgres_M55_C1(postgres: Engine) -> None:
    url = postgres.url.render_as_string(hide_password=False)
    downgrade(url)
    _seeded_roundtrip_030(url)
