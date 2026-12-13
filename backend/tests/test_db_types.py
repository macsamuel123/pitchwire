"""M1-C6: the portable Embedding column works on SQLite and on PostgreSQL+pgvector."""

from __future__ import annotations

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

import models

VECTOR = [0.5] * 1536


def _insert_and_read_back(session: Session) -> list[float]:
    lead = models.Lead(company_name="Example Co", job_title="Data Engineer", jd_embedding=VECTOR)
    session.add(lead)
    session.commit()
    stored: list[float] = session.execute(select(models.Lead.jd_embedding)).scalar_one()
    return [float(x) for x in stored]


def test_lead_with_embedding_on_sqlite_M1_C6(db: Session) -> None:
    assert _insert_and_read_back(db) == VECTOR


@pytest.mark.postgres
def test_lead_with_embedding_on_postgres_M1_C6(postgres: Engine) -> None:
    with Session(postgres) as session:
        assert _insert_and_read_back(session) == VECTOR
        distance: float = session.execute(
            select(models.Lead.jd_embedding.cosine_distance(VECTOR))
        ).scalar_one()
        assert distance == pytest.approx(0.0, abs=1e-6)
