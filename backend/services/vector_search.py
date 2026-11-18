from typing import List
from sqlalchemy.orm import Session
from pgvector.sqlalchemy import Vector
from sqlalchemy import select, func
import models
import schemas


def find_similar_capabilities(
    db: Session,
    query_embedding: List[float],
    top_k: int = 5,
) -> List[schemas.SimilarCapability]:
    """Return top_k capabilities ordered by cosine similarity to query_embedding."""
    results = (
        db.execute(
            select(
                models.Capability,
                (1 - models.Capability.vector_embedding.cosine_distance(query_embedding)).label("similarity"),
            )
            .where(models.Capability.vector_embedding.isnot(None))
            .order_by(models.Capability.vector_embedding.cosine_distance(query_embedding))
            .limit(top_k)
        )
        .all()
    )
    return [
        schemas.SimilarCapability(**cap.__dict__, similarity=float(sim))
        for cap, sim in results
    ]


def find_similar_leads(
    db: Session,
    query_embedding: List[float],
    top_k: int = 10,
) -> List[models.Lead]:
    """Return leads whose JD embedding is most similar to the query."""
    results = (
        db.execute(
            select(models.Lead)
            .where(models.Lead.jd_embedding.isnot(None))
            .order_by(models.Lead.jd_embedding.cosine_distance(query_embedding))
            .limit(top_k)
        )
        .scalars()
        .all()
    )
    return list(results)
